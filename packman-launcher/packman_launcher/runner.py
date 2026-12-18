"""Runs one launched script at a time and reports output and exit through a queue the GUI polls.

Linux: the script gets a pseudo-terminal as its controlling terminal, so scripts that need a TTY
(`docker exec -it`) work, and Stop sends Ctrl+C through it exactly like a person in a terminal would.
If the script is still running after `grace_s`, its process group gets SIGTERM, then SIGKILL.
Only the process group this runner created is signalled; nothing else on the machine.
Windows (development only): pipes, CTRL_BREAK, then terminate."""
from __future__ import annotations

import codecs
import os
import queue
import re
import signal
import subprocess
import threading

_ANSI = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]|\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)|\x1b[()][A-Za-z0-9]")
POSIX = os.name == "posix"


def strip_ansi(text: str) -> str:
    return _ANSI.sub("", text).replace("\r\n", "\n").replace("\r", "\n")


class ProcessRunner:
    def __init__(self, events: queue.Queue, grace_s: float = 30.0, term_s: float = 5.0):
        self.events = events
        self.grace_s, self.term_s = grace_s, term_s
        self._proc: subprocess.Popen | None = None
        self._master: int | None = None
        self._lock = threading.Lock()
        self.returncode: int | None = None

    @property
    def running(self) -> bool:
        return self._proc is not None and self._proc.poll() is None

    # ------------------------------------------------------------------ start
    def start(self, argv: list[str], cwd: str) -> None:
        with self._lock:
            if self.running:
                raise RuntimeError("a script is already running")
            self.returncode = None
            try:
                self._proc, reader = self._spawn(argv, cwd)
            except OSError as e:
                self._proc = None
                self.events.put(("output", f"could not start {argv[0]}: {e}\n"))
                self.returncode = -1
                self.events.put(("exit", -1))
                return
        threading.Thread(target=self._pump, args=(reader,), daemon=True).start()

    def _spawn(self, argv, cwd):
        if not POSIX:
            proc = subprocess.Popen(argv, cwd=cwd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                    stderr=subprocess.STDOUT, creationflags=subprocess.CREATE_NEW_PROCESS_GROUP)
            fd = proc.stdout.fileno()
            return proc, lambda: os.read(fd, 4096)
        import fcntl
        import pty
        import termios
        master, slave = pty.openpty()

        def controlling_tty():  # runs in the child after setsid(): make the pty its terminal
            fcntl.ioctl(0, termios.TIOCSCTTY, 0)

        try:
            proc = subprocess.Popen(argv, cwd=cwd, stdin=slave, stdout=slave, stderr=slave, start_new_session=True,
                                    preexec_fn=controlling_tty, env={**os.environ, "TERM": "dumb"})
        except OSError:
            os.close(master)
            raise
        finally:
            os.close(slave)
        self._master = master
        return proc, lambda: os.read(master, 4096)

    def _pump(self, read) -> None:
        decoder = codecs.getincrementaldecoder("utf-8")("replace")
        while True:
            try:
                chunk = read()
            except OSError:   # EIO: the pty closed because every process using it ended
                chunk = b""
            if not chunk:
                break
            self.events.put(("output", strip_ansi(decoder.decode(chunk))))
        tail = decoder.decode(b"", final=True)
        if tail:
            self.events.put(("output", strip_ansi(tail)))
        code = self._proc.wait()
        if self._proc.stdout is not None:
            self._proc.stdout.close()
        with self._lock:
            if self._master is not None:
                os.close(self._master)
                self._master = None
        self.returncode = code
        self.events.put(("exit", code))

    # ------------------------------------------------------------------ input
    def send_line(self, text: str) -> bool:
        """Types text + Enter into the script's terminal. False if nothing is there to receive it."""
        with self._lock:
            if self._master is None or not self.running:
                return False
            try:
                os.write(self._master, text.encode() + b"\r")   # the Enter key; the terminal turns it into \n
            except OSError:
                return False
            return True

    @property
    def hides_input(self) -> bool:
        """True while the script's terminal does not echo, e.g. at a sudo password prompt."""
        with self._lock:
            if self._master is None:
                return False
            import termios
            try:
                return not termios.tcgetattr(self._master)[3] & termios.ECHO
            except (OSError, termios.error):
                return False

    # ------------------------------------------------------------------ stop
    def stop(self) -> None:
        """Non-blocking. Ctrl+C first; escalation happens in a background thread."""
        proc = self._proc
        if proc is None or proc.poll() is not None:
            return
        self.events.put(("output", "\n[launcher] stopping (Ctrl+C) ...\n"))
        self._interrupt(proc)
        threading.Thread(target=self._escalate, args=(proc,), daemon=True).start()

    def _interrupt(self, proc) -> None:
        try:
            if POSIX:
                os.write(self._master, b"\x03")
            else:
                proc.send_signal(signal.CTRL_BREAK_EVENT)
        except OSError:
            pass

    def _escalate(self, proc) -> None:
        for sig, wait in (("TERM", self.grace_s), ("KILL", self.term_s)):
            try:
                proc.wait(timeout=wait)
                return
            except subprocess.TimeoutExpired:
                pass
            self.events.put(("output", f"\n[launcher] still running; sending SIG{sig} to the launched process group\n"))
            self._signal_group(proc, sig)

    @staticmethod
    def _signal_group(proc, sig: str) -> None:
        try:
            if POSIX:
                os.killpg(proc.pid, getattr(signal, f"SIG{sig}"))   # the group = session started by start()
            elif sig == "TERM":
                proc.terminate()
            else:
                proc.kill()
        except (ProcessLookupError, PermissionError, OSError):
            pass
