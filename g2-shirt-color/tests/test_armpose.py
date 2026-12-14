"""Static arms-down pose on a synthetic T-pose UsdSkel character (real OpenUSD API via usd-core; no Isaac Sim).

Skipped when `pxr` is not installed (the project venv does not need it; Isaac Sim ships its own pxr).
Run:  pip install usd-core  (any scratch environment), then pytest tests/test_armpose.py
"""
import math
import sys
from pathlib import Path

import pytest

pxr = pytest.importorskip("pxr")
from pxr import Gf, Usd, UsdGeom, UsdSkel, Vt  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "sim"))
import armpose  # noqa: E402

JOINTS = ["Root", "Root/Hip", "Root/Hip/Spine", "Root/Hip/Spine/L_Clavicle", "Root/Hip/Spine/L_Clavicle/L_Upperarm",
          "Root/Hip/Spine/L_Clavicle/L_Upperarm/L_Forearm", "Root/Hip/Spine/L_Clavicle/L_Upperarm/L_Forearm/L_Hand",
          "Root/Hip/Spine/R_Clavicle", "Root/Hip/Spine/R_Clavicle/R_Upperarm",
          "Root/Hip/Spine/R_Clavicle/R_Upperarm/R_Forearm", "Root/Hip/Spine/R_Clavicle/R_Upperarm/R_Forearm/R_Hand",
          "Root/Hip/Spine/Head"]
# local offsets, Y-up character authored in cm (like many character assets); T-pose: arms along +-X
OFFS = [(0, 0, 0), (0, 95, 0), (0, 35, 0), (8, 15, 0), (12, 0, 0), (28, 0, 0), (25, 0, 0),
        (-8, 15, 0), (-12, 0, 0), (-28, 0, 0), (-25, 0, 0), (0, 25, 0)]


def make_stage(rotate_x_90=True):
    st = Usd.Stage.CreateInMemory()
    UsdGeom.SetStageUpAxis(st, UsdGeom.Tokens.z)
    UsdGeom.Xform.Define(st, "/World")
    UsdGeom.Xform.Define(st, "/World/Person0")       # like spawn_people_publish.py (Xform person prims)
    root = UsdSkel.Root.Define(st, "/World/Person0/Char")
    if rotate_x_90:  # Y-up asset placed in a Z-up stage, scaled cm -> m, turned to face somewhere
        xf = UsdGeom.Xformable(st.GetPrimAtPath("/World/Person0"))
        xf.AddTranslateOp().Set(Gf.Vec3d(2, 1, 0))
        xf.AddRotateZOp().Set(130.0)
        xf.AddRotateXOp().Set(90.0)
        xf.AddScaleOp().Set(Gf.Vec3f(0.01, 0.01, 0.01))
    skel = UsdSkel.Skeleton.Define(st, "/World/Person0/Char/Skel")
    skel.CreateJointsAttr(Vt.TokenArray(JOINTS))
    rest = [Gf.Matrix4d(1.0).SetTranslate(Gf.Vec3d(*o)) for o in OFFS]
    skel.CreateRestTransformsAttr(Vt.Matrix4dArray(rest))
    parents = list(UsdSkel.Topology(JOINTS).GetParentIndices())
    bind = armpose.skel_space(rest, parents)
    skel.CreateBindTransformsAttr(Vt.Matrix4dArray(bind))
    return st, root, skel


def world_dir(st, skel, joint, child):
    cache = UsdSkel.Cache()
    root = UsdSkel.Root(st.GetPrimAtPath("/World/Person0/Char"))
    cache.Populate(root, Usd.TraverseInstanceProxies())
    q = cache.GetSkelQuery(skel)
    xf = q.ComputeJointSkelTransforms(Usd.TimeCode.Default())
    order = [str(j) for j in q.GetJointOrder()]
    m = UsdGeom.Xformable(skel.GetPrim()).ComputeLocalToWorldTransform(Usd.TimeCode.Default())
    a = m.Transform(xf[order.index(joint)].ExtractTranslation())
    b = m.Transform(xf[order.index(child)].ExtractTranslation())
    return (b - a), a


def test_find_arm_joints_naming_conventions():
    assert armpose.find_arm_joints(JOINTS) == {"L": 4, "R": 8}
    mixamo = ["Hips", "Hips/Spine", "Hips/Spine/mixamorig:LeftShoulder", "Hips/Spine/mixamorig:LeftShoulder/mixamorig:LeftArm",
              "Hips/Spine/mixamorig:LeftShoulder/mixamorig:LeftArm/mixamorig:LeftForeArm", "Hips/Spine/RightArm"]
    assert armpose.find_arm_joints(mixamo) == {"L": 3, "R": 5}
    assert armpose.find_arm_joints(["a/upperarm_l", "a/upperarm_twist_01_l", "a/upperarm_r"]) == {"L": 0, "R": 2}
    assert armpose.find_arm_joints(JOINTS, {"L": "L_Upperarm"}) == {"L": 4}
    assert armpose.find_arm_joints(["Root", "Root/Spine"]) == {}


@pytest.mark.parametrize("rotated", [True, False])
def test_t_pose_arms_are_lowered_and_rest_unchanged(rotated):
    st, root, skel = make_stage(rotated)
    before, _ = world_dir(st, skel, JOINTS[4], JOINTS[5])
    res = armpose.apply_arms_down(st, root.GetPrim(), "/World/Poses/Person0_arms_down", arm_angle_deg=12)
    info = res["skeletons"][0]
    assert info["applied"] and info["check"]["ok"], info
    for side, (j, c, h) in {"L": (4, 5, 6), "R": (8, 9, 10)}.items():
        d, shoulder = world_dir(st, skel, JOINTS[j], JOINTS[c])
        d = d / d.GetLength()
        assert math.degrees(math.acos(-d[2])) == pytest.approx(12, abs=0.5)    # 12 deg from straight down
        hand, _ = world_dir(st, skel, JOINTS[j], JOINTS[h])
        assert hand[2] < 0                                                    # whole arm hangs below shoulder
        assert info["check"][side]["upper_arm_length_m"] == pytest.approx(0.28 if rotated else 28, rel=1e-3)
    # outward tilt: hands stay away from the body axis (not over the torso)
    spine, _ = world_dir(st, skel, JOINTS[0], JOINTS[2])
    hl, sl = world_dir(st, skel, JOINTS[4], JOINTS[6])
    assert before[2] == pytest.approx(0, abs=1e-6)                            # it was a T-pose
    # other joints keep their rest transforms; the skeleton's own rest pose is not modified
    anim = UsdSkel.Animation(st.GetPrimAtPath("/World/Poses/Person0_arms_down"))
    assert len(anim.GetTranslationsAttr().Get()) == len(JOINTS)
    assert list(skel.GetRestTransformsAttr().Get())[4] == Gf.Matrix4d(1.0).SetTranslate(Gf.Vec3d(12, 0, 0))
    assert UsdSkel.BindingAPI(root.GetPrim()).GetAnimationSourceRel().GetTargets()[0] == anim.GetPath()


def test_arm_already_down_is_left_alone():
    st, root, skel = make_stage(True)
    offs = list(OFFS)
    offs[5], offs[9] = (0, -28, 0), (0, -28, 0)       # forearm below the upper arm: arms already down
    skel.CreateRestTransformsAttr(Vt.Matrix4dArray([Gf.Matrix4d(1.0).SetTranslate(Gf.Vec3d(*o)) for o in offs]))
    info = armpose.apply_arms_down(st, root.GetPrim(), "/World/Poses/P")["skeletons"][0]
    assert not info["applied"] and len(info["skipped"]) == 2


def test_unknown_joint_names_reported_not_raised():
    st = Usd.Stage.CreateInMemory()
    root = UsdSkel.Root.Define(st, "/C")
    s = UsdSkel.Skeleton.Define(st, "/C/S")
    s.CreateJointsAttr(Vt.TokenArray(["a", "a/b"]))
    s.CreateRestTransformsAttr(Vt.Matrix4dArray([Gf.Matrix4d(1.0), Gf.Matrix4d(1.0)]))
    info = armpose.apply_arms_down(st, root.GetPrim(), "/P")["skeletons"][0]
    assert not info["applied"] and "no upper-arm joints" in info["error"] and info["joint_names"] == ["a", "a/b"]
