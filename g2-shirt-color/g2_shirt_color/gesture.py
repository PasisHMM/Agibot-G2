"""Greeting -> wave gesture hook ("Nice to meet you" + wave). OFF by default.

This module never talks to the robot itself. It decides WHETHER a wave may start (safety gate) and hands the
actual motion to a backend that the lab connects:

  off       nothing (default)
  dry-run   only logs "would wave" (use this first on the real robot)
  command   runs a shell command, e.g. the lab PC's existing wave script        --gesture-cmd "bash ~/wave.sh"
  python    calls a function in a Python file, e.g. the lab's wave code          --gesture-python ~/wave.py:wave
  udp       sends "play arm_wave right" to g2-gestures robot_omnihand_app.py (simulation, port 47121)

Safety gate (real robot): the target person must be measured by depth at >= min_distance_m (arm reach plus a
margin), the previous wave must be finished, a cooldown must have passed, and at most max_per_session waves run.
The real-robot backends (command, python) need explicit confirmation that a person stands at the emergency stop.
Standard library only, so it is testable everywhere.
"""
from __future__ import annotations

import importlib.util
import json
import shlex
import socket
import subprocess
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

MOVING_BACKENDS = ("command", "python")   # these can move the real robot
BACKENDS = ("off", "dry-run", "command", "python", "udp")


@dataclass
class GateConfig:
    min_distance_m: float = 1.5      # G2 arm reach is about 0.7-0.8 m from the shoulder; keep a margin
    require_distance: bool = True    # no depth measurement -> no wave
    cooldown_s: float = 15.0         # between two waves
    max_per_session: int = 20


def is_greeting_answer(answer: dict) -> bool:
    """Llama bridge answer that came from the fixed greeting rule ("Nice to meet you <name>, ...")."""
    return (answer.get("meta") or {}).get("rule") == "greeting" and bool(answer.get("ok", True))


def check_gate(person: dict | None, now: float, last_start: float | None, count: int, busy: bool,
               g: GateConfig) -> tuple[bool, str]:
    """(allowed, reason). Pure function: easy to test, no side effects."""
    if busy:
        return False, "previous wave still running"
    if count >= g.max_per_session:
        return False, f"limit of {g.max_per_session} waves per session reached"
    if last_start is not None and now - last_start < g.cooldown_s:
        return False, f"cooldown ({g.cooldown_s - (now - last_start):.0f} s left)"
    if g.require_distance:
        if person is None:
            return False, "no target person"
        d = person.get("distance_m")
        if d is None:
            return False, "distance unknown (no depth) - not waving"
        if d < g.min_distance_m:
            return False, f"person too close ({d:.2f} m < {g.min_distance_m:.2f} m)"
    return True, "ok"


# ----------------------------------------------------------------------------------------------- backends
class Backend:
    name = "base"
    moves_robot = False

    def wave(self) -> str:  # blocking; runs in a worker thread
        raise NotImplementedError


class DryRunBackend(Backend):
    name = "dry-run"

    def wave(self) -> str:
        return "dry run: the robot would wave now"


class CommandBackend(Backend):
    name = "command"
    moves_robot = True

    def __init__(self, cmd: str, timeout_s: float = 60.0):
        if not cmd:
            raise ValueError("--gesture command needs --gesture-cmd")
        self.argv, self.timeout = shlex.split(cmd), timeout_s

    def wave(self) -> str:
        r = subprocess.run(self.argv, capture_output=True, text=True, timeout=self.timeout)
        tail = (r.stdout + r.stderr).strip().splitlines()[-3:]
        if r.returncode != 0:
            raise RuntimeError(f"exit code {r.returncode}: {' | '.join(tail)}")
        return f"command finished: {' | '.join(tail)}" if tail else "command finished"


class PythonBackend(Backend):
    """Calls FUNC() from FILE ('path/to/file.py:func'). The lab connects its existing wave code here."""
    name = "python"
    moves_robot = True

    def __init__(self, spec: str):
        path, _, func = (spec or "").rpartition(":")
        if not path or not func:
            raise ValueError("--gesture python needs --gesture-python FILE.py:FUNCTION")
        mod_spec = importlib.util.spec_from_file_location("g2_lab_wave", Path(path).expanduser())
        if mod_spec is None or mod_spec.loader is None:
            raise ValueError(f"cannot load {path}")
        mod = importlib.util.module_from_spec(mod_spec)
        mod_spec.loader.exec_module(mod)
        self.fn: Callable[[], object] = getattr(mod, func)

    def wave(self) -> str:
        out = self.fn()
        return f"python wave finished: {out!r}" if out is not None else "python wave finished"


class UdpBackend(Backend):
    """Simulation only: g2-gestures/robot_omnihand_app.py (full G2 + arms, default port 47121) on 127.0.0.1."""
    name = "udp"

    def __init__(self, port: int = 47121, gesture: str = "arm_wave", side: str = "right", timeout_s: float = 3.0):
        self.port, self.cmd, self.timeout = port, f"play {gesture} {side}", timeout_s

    def wave(self) -> str:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.settimeout(self.timeout)
        try:
            s.sendto(self.cmd.encode(), ("127.0.0.1", self.port))
            reply = json.loads(s.recvfrom(65536)[0].decode())
        except (OSError, ValueError) as e:
            raise RuntimeError(f"no answer from the gesture app on udp 127.0.0.1:{self.port} ({e})") from e
        finally:
            s.close()
        if not reply.get("ok"):
            raise RuntimeError(f"gesture app: {reply}")
        return f"gesture app: {reply.get('msg', 'ok')}"


def make_backend(kind: str, cmd: str = "", py: str = "", udp_port: int = 47121,
                 confirm_estop: bool = False) -> Backend | None:
    if kind in ("", "off", None):
        return None
    if kind not in BACKENDS:
        raise ValueError(f"unknown gesture backend {kind!r} (choose {', '.join(BACKENDS)})")
    if kind in MOVING_BACKENDS and not confirm_estop:
        raise SystemExit("the gesture backend MOVES THE ROBOT: start again with --gesture-confirm-estop once a "
                         "person stands at the emergency stop and nobody is within reach of the arms")
    if kind == "dry-run":
        return DryRunBackend()
    if kind == "command":
        return CommandBackend(cmd)
    if kind == "python":
        return PythonBackend(py)
    return UdpBackend(udp_port)


# ----------------------------------------------------------------------------------------------- trigger
class GestureTrigger:
    """Call on_greeting() after the greeting sentence. Returns a decision record for the results log."""

    def __init__(self, backend: Backend, gate: GateConfig | None = None, log: Callable[[str], None] = print,
                 clock: Callable[[], float] = time.monotonic, background: bool = True):
        self.backend, self.gate, self.log, self.clock, self.background = backend, gate or GateConfig(), log, clock, \
            background
        self.last_start: float | None = None
        self.count = 0
        self.busy = False
        self.last_result: str = ""
        self._lock = threading.Lock()

    def on_greeting(self, person: dict | None = None, name: str | None = None) -> dict:
        now = self.clock()
        with self._lock:
            ok, reason = check_gate(person, now, self.last_start, self.count, self.busy, self.gate)
            if ok:
                self.busy, self.last_start, self.count = True, now, self.count + 1
        rec = {"gesture": "wave", "backend": self.backend.name, "started": ok, "reason": reason,
               "distance_m": None if person is None else person.get("distance_m")}
        self.log(f"[gesture] wave for {name or '?'}: {'START' if ok else 'skip'} ({reason})")
        if ok:
            if self.background:
                threading.Thread(target=self._run, daemon=True).start()
            else:
                self._run()
        return rec

    def _run(self) -> None:
        try:
            self.last_result = self.backend.wave()
            self.log(f"[gesture] {self.last_result}")
        except Exception as e:  # a failed gesture must never stop the demo
            self.last_result = f"failed: {e!r}"
            self.log(f"[gesture] wave failed: {e!r}")
        finally:
            with self._lock:
                self.busy = False
