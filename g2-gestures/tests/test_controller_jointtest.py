"""GestureController with a fake articulation (perfect first-order follower). Offline / synthetic."""
import pytest

from gestures_core.controller import GestureController, Part
from gestures_core.jointtest import analyze_step, plan_joint_test, summarize, write_csv
from gestures_core.library import GestureError, load_library
from gestures_core.model import ArmModel, HandModel

HM, AM = HandModel(), ArmModel()
LIB, _ = load_library()


def dofs(side="R", passive=True):
    names = [f"{side}_{n}_joint" for n in HM.order]
    if passive:
        names += [f"{side}_{n}_joint" for n in HM.passive]
    return names


class FakePlant:
    def __init__(self, names, dead=()):
        self.q = {n: 0.0 for n in names}
        self.dead = set(dead)

    def follow(self, targets, a=0.5):
        for n, v in targets.items():
            if n in self.q and n not in self.dead:
                self.q[n] += a * (v - self.q[n])


def run(ctl, plant, seconds, dt=1 / 60, t0=0.0):
    t = t0
    for _ in range(int(seconds / dt)):
        plant.follow(ctl.step(t, dict(plant.q)))
        t += dt
    return t


def test_play_fist_reaches_targets_and_couples_passive_joints():
    plant = FakePlant(dofs())
    part = Part(HM, "right", list(plant.q), passive_mode="auto", passive_has_mimic=False)
    ctl = GestureController([part])
    ctl.init_from(plant.q)
    ctl.play(LIB["fist"], 0.0)
    t = run(ctl, plant, 6.0)
    assert not ctl.busy()
    final = LIB["fist"].keyframes[1].joints
    assert plant.q["R_thumb_pip_joint"] == pytest.approx(final["thumb_pip"], abs=1e-3)
    assert plant.q["R_index_dip_joint"] == pytest.approx(1.0362 * plant.q["R_index_pip_joint"], abs=1e-3)


def test_left_hand_gets_mirrored_values():
    plant = FakePlant(dofs("L"))
    ctl = GestureController([Part(HM, "left", list(plant.q))])
    ctl.init_from(plant.q)
    ctl.play(LIB["peace"], 0.0)
    run(ctl, plant, 6.0)
    assert plant.q["L_index_abad_joint"] == pytest.approx(0.20, abs=1e-3)      # right file says -0.20
    assert plant.q["L_thumb_roll_joint"] == pytest.approx(-0.55, abs=1e-3)


def test_passive_not_commanded_when_asset_has_mimic():
    plant = FakePlant(dofs())
    part = Part(HM, "right", list(plant.q), passive_mode="auto", passive_has_mimic=True)
    ctl = GestureController([part])
    ctl.init_from(plant.q)
    out = ctl.step(0.0, plant.q)
    assert not any("dip" in n or "ring_pip" in n for n in out)


def test_freeze_stops_commands_and_capture_reads_measured():
    plant = FakePlant(dofs())
    ctl = GestureController([Part(HM, "right", list(plant.q))])
    ctl.init_from(plant.q)
    ctl.frozen = True
    assert ctl.step(0.0, plant.q) == {}
    plant.q["R_index_mcp_joint"] = 0.7                                   # moved by the Physics Inspector
    plant.q["R_thumb_roll_joint"] = 5.0                                  # out of range -> clamped on capture
    cap = ctl.capture(plant.q)
    assert cap["index_mcp"] == 0.7 and cap["thumb_roll"] == 0.73
    g = ctl.capture_gesture("probe", plant.q)
    assert g.keyframes[0].joints["index_mcp"] == 0.7


def test_missing_joints_and_unsupported_models():
    plant = FakePlant([n for n in dofs(passive=False) if "pinky" not in n])
    ctl = GestureController([Part(HM, "right", list(plant.q))])
    ctl.init_from(plant.q)
    assert ctl.part("hand").missing == ["pinky_mcp"]
    with pytest.raises(GestureError, match="not in the asset"):
        ctl.play(LIB["fist"], 0.0)
    ctl.play(LIB["peace"].__class__(**{**LIB["open"].__dict__, "keyframes": [LIB["open"].keyframes[0].__class__(
        {k: v for k, v in LIB["open"].keyframes[0].joints.items() if k != "pinky_mcp"}, 1.0, 0.0)]}), 0.0)
    with pytest.raises(GestureError, match="no arm joints"):
        ctl.play(LIB["arm_wave"], 0.0)
    with pytest.raises(GestureError):
        ctl.set_joint("wrist", 0.1)
    assert ctl.set_joint("index_mcp", 9.0) == 1.33                        # clamped to the safe limit


def test_arm_part_with_official_g2_names():
    names = [AM.joint_name(f"arm_joint{i}", "right") for i in range(1, 8)] + ["idx01_body_joint1"]
    plant = FakePlant(names)
    ctl = GestureController([Part(AM, "right", names), Part(HM, "right", names)])
    assert list(ctl.parts) == ["arm:right"]                               # no hand joints -> no hand part
    ctl.init_from(plant.q)
    msgs = ctl.play(LIB["arm_raise_hand"], 0.0, LIB["open"])
    run(ctl, plant, 8.0)
    assert plant.q["idx62_arm_r_joint2"] == pytest.approx(-1.2, abs=1e-3)
    assert "idx01_body_joint1" not in ctl.step(9.0, plant.q)


def test_joint_test_finds_dead_joint_and_coupling():
    plant = FakePlant(dofs(), dead={"R_middle_mcp_joint"})
    part = Part(HM, "right", list(plant.q), passive_mode="coupled")
    ctl = GestureController([part])
    ctl.init_from(plant.q)
    steps = ctl.start_test(plant.q, 0.0)
    assert len(steps) == 12 and all(s["commanded_delta"] != 0 for s in steps)
    t = 0.0
    while not ctl.test.get("done") and t < 200:
        t = run(ctl, plant, 0.5, t0=t)
    s = ctl.test["summary"]
    assert s["tested"] == 12 and s["not_responding"] == ["R_middle_mcp_joint"]
    idx = next(r for r in ctl.test["results"] if r["joint"] == "R_index_pip_joint")
    assert idx["coupled"] and all(c["ok"] for c in idx["coupled"])
    assert plant.q["R_index_mcp_joint"] == pytest.approx(0.0, abs=0.02)   # returned to the initial pose


def test_jointtest_helpers(tmp_path):
    plan = plan_joint_test(["a", "b", "c"], {"a": [0, 1], "b": [-1, 0], "c": [0, 0.01]}, {"a": 1.0, "b": -1.0})
    assert plan[0]["target"] == 0.75 and plan[1]["target"] == -0.75 and "skip" in plan[2]
    r = analyze_step("a", {"a": 0, "b": 0}, {"a": 0.2, "b": 0.1}, 0.25)
    assert r["responded"] and r["unexpected_motion"] == [{"joint": "b", "measured": 0.1}]
    s = summarize([r, {"joint": "c", "skip": "x"}])
    assert s["unexpected_coupling"] and s["skipped_or_failed"][0]["joint"] == "c"
    write_csv([r], tmp_path / "t.csv")
    assert (tmp_path / "t.csv").read_text().startswith("joint,")
