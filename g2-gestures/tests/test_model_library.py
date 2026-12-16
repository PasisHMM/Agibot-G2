"""Hand / arm models, gesture files, validation, mirroring, interpolation, keyframes (offline, synthetic)."""
import json

import pytest

from gestures_core.library import (Gesture, GestureError, Keyframe, Trajectory, gesture_from_pose, load_gesture,
                                   load_library, parse_gesture, save_gesture, sequence_from_keyframes,
                                   side_keyframes, smoothstep, validate)
from gestures_core.model import ArmModel, HandModel, ModelError

HM, AM = HandModel(), ArmModel()


def test_model_matches_official_counts_and_order():
    assert len(HM.active) == 12 and len(HM.passive) == 7
    assert HM.order[0] == "thumb_roll" and HM.order[-1] == "pinky_mcp"
    assert HM.passive["index_dip"] == {**HM.passive["index_dip"], "mimic_of": "index_pip", "multiplier": 1.0362}
    for n, a in HM.active.items():           # left limits are the mirrored right limits (checked from the URDFs)
        s = a["mirror_sign"]
        assert a["urdf_left"] == sorted([s * a["urdf_right"][0], s * a["urdf_right"][1]])


def test_names_and_split():
    assert HM.joint_name("index_mcp", "right") == "R_index_mcp_joint"
    assert HM.joint_name("thumb_roll", "left") == "L_thumb_roll_joint"
    assert HM.split("/World/Hand/R_palm/R_index_mcp_joint") == ("right", "index_mcp")
    assert HM.split("L_ring_dip_joint") == ("left", "ring_dip")
    assert HM.split("R_wrist_joint") is None and HM.split("idx61_arm_r_joint1") is None
    assert AM.split("idx61_arm_r_joint1") == ("right", "arm_joint1")
    with pytest.raises(ModelError):
        HM.joint_name("index_mcp", "middle")


def test_safe_limits_are_intersection():
    assert HM.limits("thumb_roll", "right") == [0.0, 0.73]            # URDF tighter than SDK (0.942)
    assert HM.limits("thumb_roll", "left") == [-0.73, 0.0]
    assert HM.limits("thumb_mcp", "right") == pytest.approx([-0.8272860654453121, 0.0])   # SDK tighter
    assert HM.limits("index_abad", "left") == pytest.approx([-0.26, 0.26])


def test_mirror_and_coupling():
    r = {"thumb_roll": 0.5, "thumb_abad": -0.6, "index_abad": -0.2, "index_mcp": 1.0}
    l = HM.to_side(r, "left")
    assert l == {"thumb_roll": -0.5, "thumb_abad": 0.6, "index_abad": 0.2, "index_mcp": 1.0}
    assert HM.to_right(l, "left") == r
    p = HM.passive_targets({"index_pip": 1.0, "ring_mcp": 1.0})
    assert p["index_dip"] == pytest.approx(1.0362) and p["ring_pip"] == pytest.approx(0.877)


def test_builtin_library_valid_for_both_hands_and_right_arm():
    lib, errors = load_library()
    assert not errors, errors
    hand = [g for g in lib.values() if g.model == "omnihand_pro_2025"]
    arm = [g for g in lib.values() if g.model == "g2_arm"]
    assert {"open", "fist", "thumbs_up", "peace", "pointing", "pinch", "ok", "relaxed", "finger_wave"} <= set(lib)
    assert {"arm_wave", "arm_raise_hand", "arm_handshake", "arm_point", "arm_neutral"} <= set(lib)
    for g in hand:
        for side in ("right", "left"):
            assert validate(g, HM, side) == [], (g.name, side)
        assert g.source in ("experimental", "official_solver")
    for g in arm:
        assert validate(g, AM, "right") == []
        assert g.hands == ["right"] and g.status in ("unverified_directions", "verified_on_robot")
    assert lib["arm_wave"].status == "verified_on_robot"
    assert lib["finger_wave"].dynamic and not lib["open"].dynamic


def test_validation_errors():
    g = parse_gesture({"name": "bad", "model": "omnihand_pro_2025", "keyframes": [
        {"joints": {"index_mcp": 2.0, "index_dip": 0.5, "wrist": 0.1}}]})
    issues = validate(g, HM, "right")
    assert any("outside" in i for i in issues) and any("passive" in i for i in issues) and any("unknown" in i for i in issues)
    # the runtime (loaded asset) limits win
    ok = parse_gesture({"name": "ok1", "model": "omnihand_pro_2025", "keyframes": [{"joints": {"index_mcp": 1.0}}]})
    assert validate(ok, HM, "right", {"index_mcp": [0.0, 0.5]})
    assert validate(ok, AM, "right") == ["gesture ok1 is for model omnihand_pro_2025, not g2_arm"]
    right_only = parse_gesture({"name": "r", "model": "g2_arm", "hands": ["right"], "keyframes": [{"joints": {"arm_joint4": -0.5}}]})
    assert "not defined for the left" in validate(right_only, AM, "left")[0]


def test_parse_errors_and_degrees(tmp_path):
    with pytest.raises(GestureError):
        parse_gesture({"name": "x y", "model": "m", "keyframes": [{"joints": {"a": 1}}]})
    with pytest.raises(GestureError):
        parse_gesture({"name": "x", "model": "m", "keyframes": []})
    with pytest.raises(GestureError):
        parse_gesture({"name": "x", "model": "m", "keyframes": [{"joints": {"a": 1}, "duration_s": 0}]})
    g = parse_gesture({"name": "d", "model": "omnihand_pro_2025", "units": "deg",
                       "keyframes": [{"joints": {"index_mcp": 45}}]})
    assert g.keyframes[0].joints["index_mcp"] == pytest.approx(0.7853981)
    p = tmp_path / "broken.json"
    p.write_text("{nope")
    with pytest.raises(GestureError):
        load_gesture(p)
    lib, errs = load_library([tmp_path])
    assert lib == {} and len(errs) == 1


def test_save_load_and_left_capture_roundtrip(tmp_path):
    left_pose = {"thumb_roll": -0.4, "thumb_abad": 0.5, "index_abad": 0.1, "index_mcp": 0.9, "R_noise": 3}
    g = gesture_from_pose("my_pose", left_pose, "left", HM)
    assert g.convention == "right" and g.keyframes[0].joints["thumb_roll"] == 0.4   # stored mirrored
    p = save_gesture(g, tmp_path)
    with pytest.raises(GestureError):
        save_gesture(g, tmp_path)                       # no silent overwrite
    g2 = load_gesture(p)
    back = side_keyframes(g2, HM, "left")[0].joints
    assert back == {"thumb_roll": -0.4, "thumb_abad": 0.5, "index_abad": 0.1, "index_mcp": 0.9}
    assert json.loads(p.read_text())["source"] == "custom"


def test_trajectory_smooth_and_velocity_limited():
    assert smoothstep(0) == 0 and smoothstep(1) == 1 and smoothstep(0.5) == 0.5
    start = {"index_mcp": 0.0, "index_pip": 0.0}
    tr = Trajectory(start, [Keyframe({"index_mcp": 1.2}, duration_s=0.1)], {"index_mcp": 2.22}, speed_factor=0.5)
    assert tr.duration == pytest.approx(1.5 * 1.2 / (0.5 * 2.22))       # stretched to respect the speed limit
    ts = [i * tr.duration / 200 for i in range(201)]
    vals = [tr.sample(t)["index_mcp"] for t in ts]
    assert vals[0] == 0 and vals[-1] == pytest.approx(1.2)
    peak = max(abs(b - a) / (tr.duration / 200) for a, b in zip(vals, vals[1:]))
    assert peak <= 0.5 * 2.22 * 1.01
    assert tr.sample(0.3)["index_pip"] == 0.0                              # untouched joints keep their value


def test_keyframe_sequence_timing_and_holds():
    kfs = [Keyframe({"a": 1.0}, 1.0, 0.5), Keyframe({"a": 0.0}, 1.0, 0.0)]
    tr = Trajectory({"a": 0.0}, kfs, {"a": 100.0})
    assert tr.duration == pytest.approx(2.5)
    assert tr.sample(1.2)["a"] == pytest.approx(1.0)                      # holding
    assert tr.sample(2.0)["a"] == pytest.approx(0.5)                      # halfway back
    assert tr.done(2.5)
    g = sequence_from_keyframes("seq", [{"index_mcp": 0.5}, {"index_mcp": 1.0}], "right", HM, [1.0, 2.0])
    assert [k.duration_s for k in g.keyframes] == [1.0, 2.0] and g.dynamic
    with pytest.raises(GestureError):
        sequence_from_keyframes("seq", [{"index_mcp": 0.5}], "right", HM, [1.0, 2.0])
