import os
import queue
import sys
import tempfile
import textwrap
import time
import unittest
from pathlib import Path

from packman_launcher.runner import ProcessRunner, strip_ansi


def collect(events, until_exit=True, timeout=20.0):
    """Drains the event queue the way the GUI does; returns (output text, exit code)."""
    text, code, end = [], None, time.monotonic() + timeout
    while time.monotonic() < end:
        try:
            kind, value = events.get(timeout=0.1)
        except queue.Empty:
            continue
        if kind == "output":
            text.append(value)
        elif kind == "exit":
            code = value
            if until_exit:
                break
    return "".join(text), code


class RunnerTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.events = queue.Queue()
        self.runner = ProcessRunner(self.events, grace_s=3.0, term_s=2.0)

    def tearDown(self):
        if self.runner.running:
            self.runner.stop()
            collect(self.events)
        self.tmp.cleanup()

    def script(self, body):
        p = Path(self.tmp.name) / "child.py"
        p.write_text(textwrap.dedent(body))
        return [sys.executable, "-u", str(p)]

    def test_output_from_stdout_and_stderr_and_exit_code_arrive(self):
        self.runner.start(self.script("""
            import sys
            print('hello out')
            print('hello err', file=sys.stderr)
            sys.exit(3)
        """), self.tmp.name)
        text, code = collect(self.events)
        self.assertIn("hello out", text)
        self.assertIn("hello err", text)
        self.assertEqual(code, 3)
        self.assertFalse(self.runner.running)
        self.assertEqual(self.runner.returncode, 3)

    def test_runs_in_the_given_folder(self):
        self.runner.start(self.script("import os; print('cwd=' + os.getcwd())"), self.tmp.name)
        text, _ = collect(self.events)
        self.assertIn(os.path.realpath(self.tmp.name), os.path.realpath(text.split("cwd=")[1].strip()))

    def test_stop_ends_a_long_running_process(self):
        self.runner.start(self.script("""
            import time
            print('started', flush=True)
            time.sleep(120)
        """), self.tmp.name)
        self.assertTrue(self.runner.running)
        time.sleep(0.5)
        t0 = time.monotonic()
        self.runner.stop()
        _, code = collect(self.events)
        self.assertIsNotNone(code)
        self.assertLess(time.monotonic() - t0, 10)
        self.assertFalse(self.runner.running)

    def test_second_start_while_running_is_refused(self):
        self.runner.start(self.script("import time; time.sleep(30)"), self.tmp.name)
        with self.assertRaises(RuntimeError):
            self.runner.start(self.script("print(1)"), self.tmp.name)

    def test_missing_program_is_reported_as_output_and_exit(self):
        self.runner.start(["definitely-not-a-program-xyz"], self.tmp.name)
        text, code = collect(self.events)
        self.assertIn("could not start", text)
        self.assertEqual(code, -1)
        self.assertEqual(self.runner.returncode, -1)

    def test_a_cut_off_character_at_the_end_is_shown_not_lost(self):
        self.runner.start(self.script("""
            import sys
            sys.stdout.buffer.write(b"end:\\xe2\\x82")   # first two bytes of a 3-byte character
            sys.stdout.flush()
        """), self.tmp.name)
        text, code = collect(self.events)
        self.assertEqual(code, 0)
        self.assertIn("end:\ufffd", text)

    def test_stop_when_idle_does_nothing(self):
        self.runner.stop()
        self.assertFalse(self.runner.running)

    @unittest.skipUnless(os.name == "posix", "pseudo-terminal and Ctrl+C path exist only on Linux")
    def test_stop_sends_ctrl_c_so_the_script_can_clean_up(self):
        self.runner.start(self.script("""
            import sys, time
            print('tty' if sys.stdout.isatty() else 'no tty', flush=True)
            try:
                time.sleep(60)
            except KeyboardInterrupt:
                print('cleanup ran', flush=True)
                sys.exit(130)
        """), self.tmp.name)
        time.sleep(1.0)
        self.runner.stop()
        text, code = collect(self.events)
        self.assertIn("tty", text.splitlines()[0])
        self.assertIn("cleanup ran", text)
        self.assertEqual(code, 130)

    @unittest.skipUnless(os.name == "posix", "process groups are POSIX")
    def test_stop_escalates_when_ctrl_c_is_ignored_and_kills_children(self):
        marker = Path(self.tmp.name) / "child.pid"
        self.runner.start(self.script(f"""
            import signal, subprocess, sys, time
            signal.signal(signal.SIGINT, signal.SIG_IGN)
            child = subprocess.Popen([sys.executable, '-c', 'import signal,time; signal.signal(signal.SIGINT, signal.SIG_IGN); time.sleep(120)'])
            open({str(marker)!r}, 'w').write(str(child.pid))
            print('ready', flush=True)
            time.sleep(120)
        """), self.tmp.name)
        for _ in range(50):
            if marker.exists() and marker.read_text():
                break
            time.sleep(0.1)
        child_pid = int(marker.read_text())
        self.runner.stop()
        _, code = collect(self.events)
        self.assertIsNotNone(code)
        time.sleep(0.5)
        with self.assertRaises(ProcessLookupError):
            os.kill(child_pid, 0)


class StripAnsiTest(unittest.TestCase):
    def test_colour_codes_are_removed(self):
        self.assertEqual(strip_ansi("\x1b[1;36m[full]\x1b[0m starting"), "[full] starting")

    def test_window_title_sequences_are_removed(self):
        self.assertEqual(strip_ansi("\x1b]0;title\x07text"), "text")

    def test_carriage_returns_become_newlines(self):
        self.assertEqual(strip_ansi("a\r\nb\rc"), "a\nb\nc")


if __name__ == "__main__":
    unittest.main()
