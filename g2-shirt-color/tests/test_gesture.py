"""Greeting -> wave hook: safety gate, backends, trigger (no robot, no ROS, no Isaac Sim)."""
from __future__ import annotations

import json
import socket
import sys
import threading

import pytest

from g2_shirt_color.gesture import (CommandBackend, DryRunBackend, GateConfig, GestureTrigger, PythonBackend,
                                   UdpBackend, check_gate, is_greeting_answer, make_backend)

G = GateConfig(min_distance_m=1.5, require_distance=True, cooldown_s=15.0, max_per_session=3)


@pytest.mark.parametrize("person,last,count,busy,ok,why", [
    ({"distance_m": 2.0}, None, 0, False, True, "ok"),
    ({"distance_m": 1.0}, None, 0, False, False, "too close"),
    ({"distance_m": None}, None, 0, False, False, "distance unknown"),
    (None, None, 0, False, False, "no target"),
    ({"distance_m": 2.0}, 95.0, 0, False, False, "cooldown"),       # now=100, 5 s after the last wave
    ({"distance_m": 2.0}, 80.0, 0, False, True, "ok"),              # 20 s after
    ({"distance_m": 2.0}, None, 3, False, False, "limit"),
    ({"distance_m": 2.0}, None, 0, True, False, "still running"),
])
def test_gate(person, last, count, busy, ok, why):
    allowed, reason = check_gate(person, 100.0, last, count, busy, G)
    assert allowed is ok and why in reason, reason


def test_gate_without_distance_requirement_for_simulation():
    assert check_gate(None, 0.0, None, 0, False, GateConfig(require_distance=False))[0]


def test_is_greeting_answer_only_for_the_fixed_rule():
    assert is_greeting_answer({"ok": True, "meta": {"rule": "greeting"}, "text": "Nice to meet you Anna, ..."})
    assert not is_greeting_answer({"ok": True, "meta": {}, "text": "Nice to meet you too!"})   # free Llama text
    assert not is_greeting_answer({"ok": False, "meta": {"rule": "greeting"}})


def test_moving_backends_need_estop_confirmation(tmp_path):
    with pytest.raises(SystemExit):
        make_backend("command", cmd="echo wave")
    with pytest.raises(SystemExit):
        make_backend("python", py=f"{tmp_path}/w.py:wave")
    assert make_backend("off") is None
    assert isinstance(make_backend("dry-run"), DryRunBackend)
    assert isinstance(make_backend("udp"), UdpBackend)


def test_trigger_starts_once_then_cooldown_and_logs():
    t = [100.0]
    calls, logs = [], []

    class B(DryRunBackend):
        def wave(self):
            calls.append(1)
            return "waved"

    tr = GestureTrigger(B(), G, log=logs.append, clock=lambda: t[0], background=False)
    r1 = tr.on_greeting({"distance_m": 2.0}, "Anna")
    t[0] += 5
    r2 = tr.on_greeting({"distance_m": 2.0}, "Tom")
    assert r1["started"] and not r2["started"] and "cooldown" in r2["reason"]
    assert calls == [1] and tr.count == 1 and not tr.busy
    assert any("START" in m for m in logs) and any("waved" in m for m in logs)


def test_failing_backend_never_raises_and_frees_the_gate():
    class Bad(DryRunBackend):
        def wave(self):
            raise RuntimeError("arm busy")

    tr = GestureTrigger(Bad(), GateConfig(require_distance=False, cooldown_s=0), log=lambda m: None,
                        background=False)
    assert tr.on_greeting()["started"]
    assert "arm busy" in tr.last_result and not tr.busy
    assert tr.on_greeting()["started"]          # next greeting can wave again


def test_python_backend_calls_lab_function(tmp_path):
    f = tmp_path / "lab_wave.py"
    f.write_text("CALLS = []\ndef wave():\n    CALLS.append(1)\n    return 'done'\n", encoding="utf-8")
    b = PythonBackend(f"{f}:wave")
    assert "done" in b.wave()
    with pytest.raises(ValueError):
        PythonBackend("no_function_given.py")


def test_command_backend_success_and_failure():
    ok = CommandBackend(f'"{sys.executable}" -c "print(\'waved\')"')
    assert "waved" in ok.wave()
    bad = CommandBackend(f'"{sys.executable}" -c "import sys; print(\'joint error\'); sys.exit(3)"')
    with pytest.raises(RuntimeError, match="exit code 3"):
        bad.wave()


def test_udp_backend_talks_to_gesture_app_protocol():
    srv = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    srv.bind(("127.0.0.1", 0))
    port, got = srv.getsockname()[1], []

    def serve():
        data, addr = srv.recvfrom(8192)
        got.append(data.decode())
        srv.sendto(json.dumps({"ok": True, "msg": "playing arm_wave"}).encode(), addr)

    th = threading.Thread(target=serve, daemon=True)
    th.start()
    try:
        assert "playing arm_wave" in UdpBackend(port).wave()
    finally:
        th.join(2)
        srv.close()
    assert got == ["play arm_wave right"]


def test_udp_backend_without_app_raises():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()                                     # nobody listens there
    with pytest.raises(RuntimeError):
        UdpBackend(port, timeout_s=0.3).wave()
