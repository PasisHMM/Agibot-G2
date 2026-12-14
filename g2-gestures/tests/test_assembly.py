"""G2 + OmniHand assembly on SYNTHETIC USD files with real OpenUSD (usd-core). Skipped without `pxr`."""
import json
import math

import pytest

pxr = pytest.importorskip("pxr")
from pxr import Gf, Sdf, Usd, UsdGeom, UsdPhysics  # noqa: E402

from gestures_core import assembly  # noqa: E402
from gestures_core.assets import load_config  # noqa: E402


def body(st, path, xyz=(0, 0, 0)):
    x = UsdGeom.Xform.Define(st, path)
    x.AddTranslateOp().Set(Gf.Vec3d(*xyz))
    UsdPhysics.RigidBodyAPI.Apply(x.GetPrim())
    return path


def joint(st, path, b0, b1, kind="fixed"):
    j = (UsdPhysics.FixedJoint if kind == "fixed" else UsdPhysics.RevoluteJoint).Define(st, path)
    if b0:
        j.CreateBody0Rel().SetTargets([b0])
    if b1:
        j.CreateBody1Rel().SetTargets([b1])
    return j


def make_robot(path):
    st = Usd.Stage.CreateNew(str(path))
    UsdGeom.SetStageUpAxis(st, UsdGeom.Tokens.z)
    root = UsdGeom.Xform.Define(st, "/g2")
    st.SetDefaultPrim(root.GetPrim())
    UsdPhysics.ArticulationRootAPI.Apply(root.GetPrim())
    body(st, "/g2/base_link")
    joint(st, "/g2/joints/root_joint", None, "/g2/base_link")
    for s, y in (("l", 0.3), ("r", -0.3)):
        n = {"l": 2, "r": 6}[s]
        body(st, f"/g2/arm_{s}_link7", (0.4, y, 1.2))
        joint(st, f"/g2/joints/idx{n}6_arm_{s}_joint6", "/g2/base_link", f"/g2/arm_{s}_link7", "rev")
        body(st, f"/g2/arm_{s}_end_link", (0.5, y, 1.2))
        joint(st, f"/g2/joints/arm_{s}_end_joint", f"/g2/arm_{s}_link7", f"/g2/arm_{s}_end_link")
        body(st, f"/g2/gripper_{s}_base_link", (0.55, y, 1.2))
        joint(st, f"/g2/joints/idx{n}8_gripper_{s}_joint", f"/g2/arm_{s}_end_link", f"/g2/gripper_{s}_base_link")
        body(st, f"/g2/gripper_{s}_finger", (0.6, y, 1.2))
        joint(st, f"/g2/joints/idx{n}9_gripper_{s}_finger_joint", f"/g2/gripper_{s}_base_link", f"/g2/gripper_{s}_finger", "rev")
    st.Save()


def make_hand(path, P):
    st = Usd.Stage.CreateNew(str(path))
    root = UsdGeom.Xform.Define(st, "/hand")
    st.SetDefaultPrim(root.GetPrim())
    UsdPhysics.ArticulationRootAPI.Apply(root.GetPrim())
    body(st, "/hand/base_link")
    body(st, "/hand/link", (0, 0, 0.1))
    joint(st, "/hand/root_joint", None, "/hand/base_link")                # world fix from the URDF importer
    joint(st, f"/hand/{P}_index_mcp_joint", "/hand/base_link", "/hand/link", "rev")
    st.Save()


@pytest.fixture()
def files(tmp_path):
    make_robot(tmp_path / "g2.usda")
    make_hand(tmp_path / "left.usda", "L")
    make_hand(tmp_path / "right.usda", "R")
    return tmp_path


def test_transform_helpers():
    m = assembly.offset_matrix([0.1, 0, 0], [0, 0, 90])
    assert Gf.IsClose(m.Transform(Gf.Vec3d(1, 0, 0)), Gf.Vec3d(0.1, 1, 0), 1e-9)      # yaw 90: x -> y, then translate
    r = assembly.rpy_rotation([90, 0, 90])          # fixed X then Z: y -> z -> z ; x -> x -> y
    assert Gf.IsClose(r.TransformDir(Gf.Vec3d(0, 1, 0)), Gf.Vec3d(0, 0, 1), 1e-9)
    assert Gf.IsClose(r.TransformDir(Gf.Vec3d(1, 0, 0)), Gf.Vec3d(0, 1, 0), 1e-9)
    p, q = assembly.relative_pose(assembly.offset_matrix([1, 2, 3], [0, 0, 90]) * assembly.offset_matrix([5, 0, 0], [0, 0, 0]),
                                  assembly.offset_matrix([5, 0, 0], [0, 0, 0]))
    assert Gf.IsClose(Gf.Vec3d(p), Gf.Vec3d(1, 2, 3), 1e-6) and abs(abs(q.GetReal()) - math.cos(math.pi / 4)) < 1e-6


@pytest.mark.parametrize("mode", ["single", "multi"])
def test_compose_attaches_both_hands_and_removes_grippers(files, mode):
    cfg = load_config(overrides={"articulation": mode})
    cfg["hands"]["right"]["translation"] = [0.0, 0.0, 0.02]
    before = (files / "g2.usda").read_text()
    st = Usd.Stage.CreateInMemory()
    UsdGeom.SetStageUpAxis(st, UsdGeom.Tokens.z)
    rep = assembly.compose(st, cfg, str(files / "g2.usda"), {"left": str(files / "left.usda"), "right": str(files / "right.usda")})
    assert rep["status"].startswith("ASSEMBLED"), json.dumps(rep, indent=1, default=str)
    assert assembly.check_assembly(st, rep) == []
    for side, s in (("left", "l"), ("right", "r")):
        h = rep["hands"][side]
        assert h["wrist_link"] == f"/World/G2/arm_{s}_end_link"
        assert h["hand_base_body"] == f"/World/OmniHand_{side.capitalize()}/base_link"
        assert not st.GetPrimAtPath(f"/World/G2/gripper_{s}_base_link").IsActive()
        assert not st.GetPrimAtPath(f"/World/G2/gripper_{s}_finger").IsActive()
        assert h["gripper_removed"]["bodies"] == 2
        assert not st.GetPrimAtPath(f"/World/OmniHand_{side.capitalize()}/root_joint").IsActive()
        j = UsdPhysics.FixedJoint(st.GetPrimAtPath(h["attach_joint"]))
        assert j.GetExcludeFromArticulationAttr().Get() == (mode == "multi")
        # hand base world pose == wrist world x offset
        want = assembly.offset_matrix(cfg["hands"][side]["translation"], cfg["hands"][side]["rotation_rpy_deg"]) \
            * assembly.world(st.GetPrimAtPath(h["wrist_link"]))
        got = assembly.world(st.GetPrimAtPath(h["hand_base_body"]))
        assert Gf.IsClose(got.ExtractTranslation(), want.ExtractTranslation(), 1e-6)
        # the joint frames agree: localPose0 applied to the wrist == hand base pose
        lp = Gf.Matrix4d(1.0).SetRotate(Gf.Quatd(j.GetLocalRot0Attr().Get())) 
        lp.SetTranslateOnly(Gf.Vec3d(j.GetLocalPos0Attr().Get()))
        assert Gf.IsClose((lp * assembly.world(st.GetPrimAtPath(h["wrist_link"]))).ExtractTranslation(),
                          got.ExtractTranslation(), 1e-5)
    roots = [str(p.GetPath()) for p in st.Traverse() if p.HasAPI(UsdPhysics.ArticulationRootAPI)]
    assert roots == (["/World/G2"] if mode == "single" else
                     ["/World/G2", "/World/OmniHand_Left", "/World/OmniHand_Right"])
    assert (files / "g2.usda").read_text() == before                    # original asset untouched
    # left and right hand joints keep distinct, fully qualified paths
    names = [p.GetName() for p in st.Traverse() if p.IsA(UsdPhysics.RevoluteJoint)]
    assert "L_index_mcp_joint" in names and "R_index_mcp_joint" in names


def test_export_keeps_references(files, tmp_path):
    st = Usd.Stage.CreateInMemory()
    assembly.compose(st, load_config(), str(files / "g2.usda"), {"left": str(files / "left.usda"), "right": str(files / "right.usda")})
    out = tmp_path / "out" / "g2_omnihand_pro.usda"
    out.parent.mkdir()
    st.GetRootLayer().Export(str(out))
    txt = out.read_text()
    assert "g2.usda" in txt and "left.usda" in txt and "PhysicsFixedJoint" in txt
    re = Usd.Stage.Open(str(out))
    assert not re.GetPrimAtPath("/World/G2/gripper_r_finger").IsActive()


def test_missing_wrist_and_visual_only_hand(files, tmp_path):
    cfg = load_config()
    cfg["hands"]["left"]["wrist_link"] = "/World/G2/does_not_exist"
    vis = Usd.Stage.CreateNew(str(tmp_path / "visual.usda"))
    vis.SetDefaultPrim(UsdGeom.Xform.Define(vis, "/hand").GetPrim())
    UsdGeom.Mesh.Define(vis, "/hand/mesh")
    vis.Save()
    st = Usd.Stage.CreateInMemory()
    rep = assembly.compose(st, cfg, str(files / "g2.usda"), {"left": str(files / "left.usda"), "right": str(tmp_path / "visual.usda")})
    assert rep["hands"]["left"]["status"].startswith("FAILED: wrist link not found")
    assert rep["hands"]["right"]["status"].startswith(assembly.VISUAL_ONLY)
    assert rep["status"] == assembly.VISUAL_ONLY
    assert any("no attachment joint" in m for m in assembly.check_assembly(st, rep))


def test_missing_robot():
    rep = assembly.compose(Usd.Stage.CreateInMemory(), load_config(), "", {})
    assert rep["status"].startswith("FAILED")


def test_recalibrate_moves_hand_and_joint_frame(files):
    cfg = load_config()
    st = Usd.Stage.CreateInMemory()
    rep = assembly.compose(st, cfg, str(files / "g2.usda"), {"left": str(files / "left.usda"), "right": str(files / "right.usda")})
    h = assembly.recalibrate(st, rep, "left", [0.01, 0.0, 0.03], [0, 90, 0])
    wrist = assembly.world(st.GetPrimAtPath(h["wrist_link"]))
    want = assembly.offset_matrix([0.01, 0.0, 0.03], [0, 90, 0]) * wrist
    got = assembly.world(st.GetPrimAtPath(h["hand_base_body"]))
    assert Gf.IsClose(got.ExtractTranslation(), want.ExtractTranslation(), 1e-6)
    assert h["config"]["rotation_rpy_deg"] == [0, 90, 0]
    j = UsdPhysics.FixedJoint(st.GetPrimAtPath(h["attach_joint"]))
    assert Gf.IsClose(Gf.Vec3d(j.GetLocalPos0Attr().Get()), Gf.Vec3d(0.01, 0, 0.03), 1e-5)
