"""G2 + two OmniHands: discovery, config, multi-articulation ids, side-aware control, combos (offline, synthetic)."""
import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

from gestures_core import assets
from gestures_core.combo import check_combo, load_combos, play_combo
from gestures_core.controller import GestureController, Part
from gestures_core.library import GestureError, load_library
from gestures_core.model import ArmModel, HandModel
from gestures_core.multirig import MultiRig

HM, AM = HandModel(), ArmModel()
LIB, _ = load_library()
ROOT = Path(__file__).resolve().parent.parent


# ------------------------------------------------------------------ discovery / config
@pytest.mark.parametrize("path,kind,side", [
    ("/a/agilink_omnihand_pro_description/urdf/omnihand_pro_right.urdf", "hand", "right"),
    ("/geniesim_assets/hands/OmniHand_Pro_2025/omnihand_pro_left.usd", "hand", "left"),
    ("/x/omnihand_pro_l.usda", "hand", "left"),
    ("/geniesim_assets/robot/G2_omnipicker/robot_fix.usda", "robot", None),
    ("/geniesim_assets/robot/G2_omnihand_pro/robot_fix.usda", "complete", None),
    ("/a/agilink_omnihand_description/urdf/omnihand_left.urdf", "other_hand", None),
    ("/a/readme.md", None, None),
])
def test_classify(path, kind, side):
    c = assets.classify(path)
    assert (c or {}).get("kind") == kind
    if side:
        assert c["side"] == side


def test_discover_pick_and_resolve(tmp_path):
    for rel in ["omni/urdf/omnihand_pro_right.urdf", "omni/usd/omnihand_pro_right.usd", "omni/usd/omnihand_pro_left.usd",
                "robot/G2_omnipicker/robot_fix.usda", "old/omnihand_left.urdf"]:
        p = tmp_path / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("x")
    f = assets.discover([str(tmp_path), str(tmp_path / "missing")])
    assert f["dirs"] == [str(tmp_path)] and len(f["other_hand"]) == 1
    assert assets.pick(f["hand"]["right"]).endswith("omnihand_pro_right.usd")        # USD preferred over URDF
    cfg = assets.load_config(overrides={"robot_asset": str(tmp_path / "robot/G2_omnipicker/robot_fix.usda")})
    sel = assets.resolve_assets(cfg, f)
    assert sel["problems"] == [] and sel["origin"]["left"] == "discovered" and sel["mode"] == "assemble"
    cfg2 = assets.load_config(overrides={"left_asset": str(tmp_path / "nope.usd"), "robot_asset": "/nope/g2.usd"})
    probs = assets.resolve_assets(cfg2, {"complete": [], "hand": {"left": [], "right": []}, "robot": []})["problems"]
    assert any("left: file not found" in p for p in probs) and any("right OmniHand" in p for p in probs)
    assert any("robot: file not found" in p for p in probs)


def test_config_validation_and_save(tmp_path):
    cfg = assets.load_config()
    assert cfg["articulation"] == "single" and cfg["hands"]["left"]["rotation_rpy_deg"] == [0.0, 0.0, 90.0]
    assert "EXPERIMENTAL" in cfg["hands"]["right"]["status"]
    bad = json.loads(json.dumps(cfg))
    bad["hands"]["left"]["translation"] = [0, 0, 5]
    with pytest.raises(assets.ConfigError, match="metres"):
        assets.validate_config(bad)
    bad["hands"]["left"]["translation"] = [0, 0]
    with pytest.raises(assets.ConfigError):
        assets.validate_config(bad)
    with pytest.raises(assets.ConfigError):
        assets.load_config(overrides={"articulation": "tree"})
    p = assets.save_config(cfg, tmp_path / "c.json")
    assert assets.load_config(p, {"right_wrist": "/World/G2/x"})["hands"]["right"]["wrist_link"] == "/World/G2/x"


# ------------------------------------------------------------------ articulation ids
class FakeRig:
    def __init__(self, root, names):
        self.root, self.base, self.q, self.sent = root, names, {n: 0.0 for n in names}, []

    def post_reset(self):
        self.names = list(self.base)

    def limits(self):
        return {n: [-1.0, 1.0] for n in self.names}

    def positions(self):
        return dict(self.q)

    def command(self, t):
        self.sent.append(t)
        self.q.update(t)


def test_multirig_qualifies_duplicate_names():
    a = FakeRig("/World/OmniHand_Left", ["base_joint", "L_index_mcp_joint"])
    b = FakeRig("/World/OmniHand_Right", ["base_joint", "R_index_mcp_joint"])
    m = MultiRig([a, b])
    m.post_reset()
    assert m.duplicates == ["base_joint"]
    assert "/World/OmniHand_Left|base_joint" in m.names and "L_index_mcp_joint" in m.names
    m.command({"/World/OmniHand_Right|base_joint": 0.3, "L_index_mcp_joint": 0.5})
    assert b.q["base_joint"] == 0.3 and a.q["base_joint"] == 0.0 and a.q["L_index_mcp_joint"] == 0.5
    assert HM.split("/World/OmniHand_Left|L_index_mcp_joint") == ("left", "index_mcp")


def robot_dofs():
    names = [AM.joint_name(f"arm_joint{i}", s) for s in ("left", "right") for i in range(1, 8)]
    for P in "LR":
        names += [f"{P}_{n}_joint" for n in HM.order] + [f"{P}_{n}_joint" for n in HM.passive]
    return names + ["idx01_body_joint1", "idx11_head_joint1"]


class Plant:
    def __init__(self, names):
        self.q = {n: 0.0 for n in names}

    def follow(self, t):
        for n, v in t.items():
            self.q[n] += 0.5 * (v - self.q[n])


def run(ctl, plant, seconds, t0=0.0, dt=1 / 60):
    t = t0
    for _ in range(int(seconds / dt)):
        plant.follow(ctl.step(t, dict(plant.q)))
        t += dt
    return t


def make_ctl():
    names = robot_dofs()
    plant = Plant(names)
    parts = [Part(HM, s, names) for s in ("left", "right")] + [Part(AM, s, names) for s in ("left", "right")]
    ctl = GestureController(parts)
    ctl.init_from(plant.q)
    return ctl, plant


def test_four_parts_independent_left_right():
    ctl, plant = make_ctl()
    assert sorted(ctl.parts) == ["arm:left", "arm:right", "hand:left", "hand:right"]
    ctl.play(LIB["peace"], 0.0, side="left")
    ctl.play(LIB["fist"], 0.0, side="right")
    run(ctl, plant, 8.0)
    assert plant.q["L_index_abad_joint"] == pytest.approx(0.20, abs=1e-3)        # mirrored for the left hand
    assert plant.q["R_thumb_pip_joint"] == pytest.approx(-0.90, abs=1e-3)
    assert plant.q["R_index_abad_joint"] == pytest.approx(0.0, abs=1e-3)
    assert plant.q["idx01_body_joint1"] == 0.0                                     # never commanded by gestures


def test_arm_moves_while_hand_pose_is_kept():
    ctl, plant = make_ctl()
    ctl.play(LIB["peace"], 0.0, side="right")
    t = run(ctl, plant, 5.0)
    ctl.play(LIB["arm_raise_hand"], t, None, side="right")
    t = run(ctl, plant, 8.0, t)
    assert plant.q["idx62_arm_r_joint2"] == pytest.approx(-1.2, abs=1e-3)
    assert plant.q["R_index_abad_joint"] == pytest.approx(-0.20, abs=1e-3)        # finger pose held
    ctl.set_joint("index_mcp", 0.6, "hand", "right")
    run(ctl, plant, 2.0, t)
    assert plant.q["R_index_mcp_joint"] == pytest.approx(0.6, abs=1e-3)
    assert plant.q["idx62_arm_r_joint2"] == pytest.approx(-1.2, abs=1e-3)         # arm pose held


def test_arm_gesture_refused_on_left_and_side_capture():
    ctl, plant = make_ctl()
    with pytest.raises(GestureError, match="not defined for the left"):
        ctl.play(LIB["arm_wave"], 0.0, side="left")
    plant.q["idx22_arm_l_joint2"] = -0.7
    g = ctl.capture_gesture("arm_raise_hand_left", plant.q, "arm", side="left")
    assert g.hands == ["left"] and g.keyframes[0].joints["arm_joint2"] == -0.7


def test_combos_valid_and_explicit_about_missing_left_arm():
    combos, errs = load_combos()
    assert not errs and len(combos) == 6
    for name in ("combo_raise_right_open", "combo_raise_right_peace", "combo_wave_open", "combo_point_right"):
        assert check_combo(combos[name], LIB) == []
    issues = check_combo(combos["combo_raise_both_open"], LIB)
    assert len(issues) == 1 and "arm_raise_hand_left" in issues[0] and "capture" in issues[0]
    ctl, plant = make_ctl()
    msgs = play_combo(ctl, combos["combo_point_right"], LIB, 0.0)
    assert len(msgs) == 2
    run(ctl, plant, 8.0)
    assert plant.q["R_index_mcp_joint"] == pytest.approx(0.0, abs=1e-3) and plant.q["R_middle_mcp_joint"] > 1.2
    with pytest.raises(GestureError):
        play_combo(ctl, combos["combo_raise_both_open"], LIB, 0.0)
    play_combo(ctl, combos["combo_home"], LIB, 10.0)
    run(ctl, plant, 10.0, 10.0)
    assert plant.q["R_middle_mcp_joint"] == pytest.approx(0.0, abs=1e-3)


def _bash():
    for c in (r"C:\Program Files\Git\bin\bash.exe", shutil.which("bash")):
        if c and os.path.isfile(c) and "System32" not in c:
            return c
    return None


@pytest.mark.skipif(_bash() is None, reason="bash not available")
def test_robot_launcher_arguments():
    B = _bash()
    run_ = lambda *a: subprocess.run([B, str(ROOT / "demo_robot_omnihand.sh"), *a], capture_output=True, text=True, timeout=30)
    h = run_("--help")
    for opt in ("--check", "--assemble-only", "--gesture", "--robot-asset", "--left-hand-asset", "--right-hand-asset",
                "--complete-asset", "--articulation"):
        assert opt in h.stdout
    for bad in (("--side", "up"), ("--articulation", "tree"), ("--gesture",), ("--speed", "fast"), ("--x",),
                ("--gesture", "a b")):
        assert run_(*bad).returncode == 2, bad
