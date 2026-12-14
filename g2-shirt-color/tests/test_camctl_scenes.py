"""Camera controller, UDP control and scene files (pure Python; the Isaac Sim parts are lab-only)."""
import importlib.util
import json
import math
import sys
from pathlib import Path

import pytest

SIM = Path(__file__).resolve().parent.parent / "sim"
sys.path.insert(0, str(SIM))
import camctl  # noqa: E402
import scenes  # noqa: E402

TARGETS = [(0, 0.0, "red", 1.5), (1, 120.0, "blue", 2.0), (2, 240.0, "green", 2.5)]


def test_parse_commands():
    assert camctl.parse_command("left 10") == {"cmd": "yaw", "delta": 10.0}
    assert camctl.parse_command("right 10")["delta"] == -10.0
    assert camctl.parse_command("up")["dir"] == -1
    assert camctl.parse_command("mode spin") == {"cmd": "mode", "value": "spin"}
    assert camctl.parse_command("look 2") == {"cmd": "look_at", "person": 2}
    assert camctl.parse_command('{"cmd": "set", "yaw": 90}')["yaw"] == 90
    with pytest.raises(ValueError):
        camctl.parse_command("jump")


def test_manual_steps_tilt_limits_and_reset():
    c = camctl.CameraController(TARGETS, mode="static", step_deg=5, pitch_deg=12, now=0)
    c.command("left", now=0)
    assert c.mode == "manual" and c.yaw == 5.0
    c.command("right 15", now=0)
    assert c.yaw == 350.0
    for _ in range(20):
        c.command("down", now=0)
    assert c.pitch == 45.0                       # clipped
    c.command("reset", now=0)
    assert (c.yaw, c.pitch) == (0.0, 12.0)


def test_continuous_rotation_and_stop():
    c = camctl.CameraController(TARGETS, mode="manual", now=0)
    c.command("rotate 30", now=0)
    c.step(now=0.0)
    c.step(now=2.0)
    assert abs(c.yaw - 60.0) < 1e-6 and c.moving()
    c.command("stop", now=2.0)
    c.step(now=3.0)
    assert abs(c.yaw - 60.0) < 1e-6


def test_spin_and_pause():
    c = camctl.CameraController(TARGETS, mode="spin", turn_speed=45, now=0)
    c.step(now=0); c.step(now=2)
    assert abs(c.yaw - 90) < 1e-6
    c.command("pause", now=2); c.step(now=4)
    assert abs(c.yaw - 90) < 1e-6 and not c.moving()


def test_sweep_dwell_then_turn_and_event():
    c = camctl.CameraController(TARGETS, mode="sweep", dwell_s=8, turn_speed=30, now=0)
    assert c.yaw == 0.0
    c.step(now=7.9)
    assert c.yaw == 0.0
    c.step(now=8.0)                     # start turning to person 1 at 120 deg: 4 s
    c.step(now=10.0)
    assert abs(c.yaw - 60) < 1e-6 and c.moving()
    c.step(now=12.0)
    assert c.yaw == 120.0 and not c.moving()
    assert c.events == ["looking at person 1 (blue) at 2.0 m"]


def test_look_at_and_unknown_person():
    c = camctl.CameraController(TARGETS, mode="sweep", now=0)
    st = c.command("look 2", now=0)
    assert st["mode"] == "manual" and st["yaw_deg"] == 240.0
    with pytest.raises(ValueError):
        c.command("look 9", now=0)


def test_visible_people_ground_truth():
    hf = camctl.hfov_deg(640, 304.3)
    assert 92 < hf < 94
    ppl = [{"person": 0, "x": 2.0, "y": 0.0, "label": "red"}, {"person": 1, "x": -2.0, "y": 0.0, "label": "blue"},
           {"person": 2, "x": 2.0, "y": -1.0, "label": "green"}]
    v = camctl.visible_people(ppl, (0.0, 0.0), 0.0, hf)
    assert [p["person"] for p in v] == [0, 2]
    assert v[1]["bearing_deg"] > 0           # y < 0 = right of the robot = right in the image


def test_udp_roundtrip():
    srv = camctl.UdpCommandServer(port=0)
    c = camctl.CameraController(TARGETS, now=0)
    import threading
    def serve():
        import time
        for _ in range(100):
            for text, addr in srv.poll():
                srv.reply(addr, c.command(text))
                return
            time.sleep(0.01)
    t = threading.Thread(target=serve); t.start()
    st = camctl.send_command("left 20", srv.port, timeout=2)
    t.join(); srv.close()
    assert st["yaw_deg"] == 20.0
    assert "error" in camctl.send_command("state", srv.port, timeout=0.2)


@pytest.mark.parametrize("name,n", [("basic", 3), ("extended", 6), ("group", 5), ("distance_eval", 6)])
def test_scene_files_valid(name, n):
    s = scenes.load_scene(name)
    assert len(s["people"]) == n and s["lighting"] in scenes.LIGHTING
    gt = scenes.ground_truth(s)
    assert len(gt["people"]) == n and "evaluation only" in gt["note"]


def test_basic_and_extended_match_the_specification():
    b = scenes.load_scene("basic")["people"]
    assert [(p["color"], p["distance_m"], p["angle_deg"]) for p in b] == [("red", 1.5, 0), ("blue", 2.0, 120), ("green", 2.5, 240)]
    e = scenes.load_scene("extended")["people"]
    assert [p["color"] for p in e] == ["red", "blue", "green", "yellow", "white", "black"]
    assert [p["angle_deg"] for p in e] == [0, 60, 120, 180, 240, 300]


def test_group_scene_all_in_view_from_start():
    s = scenes.load_scene("group")
    v = camctl.visible_people([dict(p, label=p["color"]) for p in s["people"]], (0.3, 0.0), 0.0, camctl.hfov_deg())
    assert len(v) == 5


def test_distance_eval_balances_color_and_distance():
    pairs = {(p["color"], p["distance_m"]) for p in scenes.load_scene("distance_eval")["people"]}
    assert pairs == {(c, d) for c in ("red", "blue") for d in (1.5, 2.5, 3.5)}


def test_scene_validation_errors(tmp_path):
    bad = {"people": [{"color": "red", "distance_m": 0.5, "angle_deg": 0},
                      {"color": "blue", "distance_m": 2.0, "angle_deg": 0}, {"color": "green", "distance_m": 2.2, "angle_deg": 2}]}
    with pytest.raises(scenes.SceneError) as e:
        scenes.resolve_scene(bad)
    assert "closer than" in str(e.value) and "apart" in str(e.value)
    with pytest.raises(scenes.SceneError):
        scenes.resolve_scene({"people": [{"color": "rainbow", "distance_m": 2, "angle_deg": 0}]})
    with pytest.raises(scenes.SceneError):
        scenes.load_scene("does_not_exist")
    p = tmp_path / "s.json"
    p.write_text(json.dumps({"name": "x", "lighting": "warm", "people": [{"color": "pink", "distance_m": 2, "angle_deg": 90, "facing": 45}]}))
    s = scenes.load_scene(str(p))
    assert scenes.facing_yaw(s["people"][0]) == 45 and abs(s["people"][0]["y"] - 2) < 1e-3


def test_facing_robot():
    p = {"x": 2.0, "y": 0.0, "facing": "robot"}
    assert abs(scenes.facing_yaw(p) - 180.0) < 1e-6
    assert math.isclose(scenes.targets(scenes.load_scene("basic"))[1][1], 120.0, abs_tol=1e-6)
