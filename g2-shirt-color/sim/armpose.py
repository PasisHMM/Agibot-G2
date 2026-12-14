"""Static "arms down" pose for UsdSkel characters (OpenUSD only: pxr; no Isaac Sim, no animation graph).

What it does, per character SkelRoot:
  1. reads the Skeleton's `joints` and `restTransforms` (joint LOCAL space; if missing, derives them from
     `bindTransforms`, which are in world/skeleton space) and concatenates them to skeleton space;
  2. finds the left / right UPPER-ARM joints by name (override with `arm_joints`), and the elbow = first child;
  3. measures the upper-arm direction in WORLD space (Skeleton prim's local-to-world transform). Only an arm that
     is roughly horizontal (T-pose) is changed; an arm already pointing down is left alone;
  4. rotates each upper-arm joint about its own origin (the shoulder) by the minimal rotation that maps the
     upper-arm direction to "down, tilted `arm_angle_deg` outwards" - forearm and hand follow, because their local
     transforms are unchanged. The outward tilt keeps the arms beside the body, off the torso and the hips;
  5. writes ONE time-independent SkelAnimation with all joints (rest values except the two upper arms) and binds it
     with `skel:animationSource` (UsdSkelBindingAPI) on the SkelRoot (and on the Skeleton if it already had one).
Mesh skinning (joint weights, geometry, materials) is not touched: the renderer deforms the mesh with the new pose.

OpenUSD facts used (openusd.org/release/api): Skeleton.restTransforms = "rest-pose transforms of each joint in
local space"; bindTransforms = "bind-pose transforms of each joint in world space"; a SkelAnimation is bound "using
the skel:animationSource property of UsdSkelBindingAPI", which is inherited down namespace; joint data of an
animation is "given in joint local space" and its joint order may differ from the Skeleton's.
"""
from __future__ import annotations

import math
import re

from pxr import Gf, Usd, UsdGeom, UsdSkel, Vt

_NS = re.compile(r"^.*[:|]")


def _leaf(token: str) -> str:
    return _NS.sub("", str(token).split("/")[-1]).lower()


def _side(leaf: str) -> str | None:
    if re.match(r"^(l|left)([_\-. ]|(?=[a-z]))", leaf) or re.search(r"([_\-. ])(l|left)$", leaf) or "left" in leaf:
        return "L"
    if re.match(r"^(r|right)([_\-. ]|(?=[a-z]))", leaf) or re.search(r"([_\-. ])(r|right)$", leaf) or "right" in leaf:
        return "R"
    return None


def is_upper_arm(leaf: str) -> bool:
    """CC / Reallusion 'L_Upperarm', 'upperarm_l', Mixamo 'LeftArm', 'arm_l'. Never forearm / clavicle / twist."""
    if any(w in leaf for w in ("fore", "lower", "twist", "roll", "clav", "hand", "finger")):
        return False
    if re.search(r"upper_?arm|uparm|arm_?upper", leaf):
        return True
    return bool(re.fullmatch(r"(l|r|left|right)[_\-. ]?arm|arm[_\-. ]?(l|r|left|right)", leaf))


def find_arm_joints(joints: list[str], override: dict | None = None) -> dict:
    """{'L': index, 'R': index} of the upper-arm joints (missing sides are left out)."""
    out = {}
    if override:
        for side, name in override.items():
            for i, j in enumerate(joints):
                if str(j) == name or str(j).endswith("/" + name) or _leaf(j) == name.lower():
                    out[side] = i
                    break
        return out
    for i, j in enumerate(joints):
        leaf = _leaf(j)
        if is_upper_arm(leaf):
            s = _side(leaf)
            if s and s not in out:
                out[s] = i
    return out


def first_child(joints: list[str], parents: list[int], idx: int) -> int | None:
    kids = [i for i, p in enumerate(parents) if p == idx]
    if not kids:
        return None
    for i in kids:  # prefer the elbow / forearm over twist helpers
        if any(w in _leaf(joints[i]) for w in ("fore", "lower", "elbow")):
            return i
    return kids[0]


def local_rest(skel: UsdSkel.Skeleton, parents: list[int]) -> list[Gf.Matrix4d]:
    rest = skel.GetRestTransformsAttr().Get()
    if rest and len(rest) == len(parents):
        return [Gf.Matrix4d(m) for m in rest]
    bind = skel.GetBindTransformsAttr().Get()
    if not bind or len(bind) != len(parents):
        raise ValueError("skeleton has neither restTransforms nor bindTransforms for all joints")
    return [Gf.Matrix4d(bind[i]) * (Gf.Matrix4d(bind[p]).GetInverse() if p >= 0 else Gf.Matrix4d(1.0))
            for i, p in enumerate(parents)]


def skel_space(local: list[Gf.Matrix4d], parents: list[int]) -> list[Gf.Matrix4d]:
    """Row-vector convention (USD): skel_xform[i] = local[i] * skel_xform[parent]."""
    out: list[Gf.Matrix4d] = [Gf.Matrix4d(1.0)] * len(local)
    done = [False] * len(local)

    def solve(i):
        if done[i]:
            return out[i]
        p = parents[i]
        out[i] = local[i] * solve(p) if p >= 0 else Gf.Matrix4d(local[i])
        done[i] = True
        return out[i]
    for i in range(len(local)):
        solve(i)
    return out


def _unit(v: Gf.Vec3d) -> Gf.Vec3d:
    n = v.GetLength()
    return v / n if n > 1e-9 else v


def arms_down_locals(local, parents, joints, skel_to_world: Gf.Matrix4d, up_world=Gf.Vec3d(0, 0, 1),
                     arm_angle_deg: float = 12.0, only_if_raised_deg: float = 45.0, override=None):
    """New local transforms (list) + report dict. Pure math on Gf matrices (unit-testable with usd-core)."""
    report = {"joints_found": {}, "changed": [], "skipped": []}
    arms = find_arm_joints(joints, override)
    report["joints_found"] = {s: str(joints[i]) for s, i in arms.items()}
    if not arms:
        report["error"] = "no upper-arm joints found by name; pass arm_joints (see joint list)"
        return list(local), report
    W = skel_space(local, parents)
    world_to_skel = skel_to_world.GetInverse()
    up = _unit(up_world)
    new = list(local)
    for side, i in sorted(arms.items()):
        c = first_child(joints, parents, i)
        if c is None:
            report["skipped"].append(f"{side}: {joints[i]} has no child joint")
            continue
        s_skel, e_skel = W[i].ExtractTranslation(), W[c].ExtractTranslation()
        s_w = skel_to_world.Transform(s_skel)
        e_w = skel_to_world.Transform(e_skel)
        a = _unit(e_w - s_w)
        below = math.degrees(math.acos(max(-1.0, min(1.0, Gf.Dot(a, -up)))))  # 0 = pointing straight down
        if below < only_if_raised_deg:
            report["skipped"].append(f"{side}: arm already {below:.0f} deg from down, left unchanged")
            continue
        horiz = a - up * Gf.Dot(a, up)
        out_dir = _unit(horiz) if horiz.GetLength() > 1e-6 else Gf.Vec3d(0, 0, 0)
        t = math.radians(arm_angle_deg)
        target = _unit(-up * math.cos(t) + out_dir * math.sin(t))
        # rotation in WORLD space, converted to skeleton space (directions), about the shoulder point
        a_s = _unit(world_to_skel.TransformDir(a))
        t_s = _unit(world_to_skel.TransformDir(target))
        rot = Gf.Rotation(a_s, t_s)
        R = Gf.Matrix4d(1.0).SetRotate(rot)
        about = Gf.Matrix4d(1.0).SetTranslate(-s_skel) * R * Gf.Matrix4d(1.0).SetTranslate(s_skel)
        new_skel = W[i] * about
        p = parents[i]
        new[i] = new_skel * (W[p].GetInverse() if p >= 0 else Gf.Matrix4d(1.0))
        report["changed"].append({"side": side, "joint": str(joints[i]), "child": str(joints[c]),
                                  "was_deg_from_down": round(below, 1), "rotation_deg": round(rot.GetAngle(), 1)})
    return new, report


def apply_arms_down(stage: Usd.Stage, skel_root_prim, anim_path: str, arm_angle_deg: float = 12.0,
                    override: dict | None = None) -> dict:
    """Author the static arms-down SkelAnimation for every Skeleton under `skel_root_prim`."""
    result = {"skelroot": str(skel_root_prim.GetPath()), "skeletons": []}
    up_world = Gf.Vec3d(0, 0, 1) if UsdGeom.GetStageUpAxis(stage) == UsdGeom.Tokens.z else Gf.Vec3d(0, 1, 0)
    skels = [p for p in Usd.PrimRange(skel_root_prim) if p.IsA(UsdSkel.Skeleton)]
    if not skels:
        result["error"] = "no Skeleton prim under the SkelRoot"
        return result
    for k, sp in enumerate(skels):
        skel = UsdSkel.Skeleton(sp)
        joints = list(skel.GetJointsAttr().Get() or [])
        info = {"skeleton": str(sp.GetPath()), "n_joints": len(joints)}
        try:
            parents = list(UsdSkel.Topology(joints).GetParentIndices())
            local = local_rest(skel, parents)
            to_world = UsdGeom.Xformable(sp).ComputeLocalToWorldTransform(Usd.TimeCode.Default())
            new, rep = arms_down_locals(local, parents, joints, to_world, up_world, arm_angle_deg, override=override)
            info.update(rep)
            if not rep["changed"]:
                info["applied"] = False
                if "error" in rep:
                    info["joint_names"] = [str(j) for j in joints]
                result["skeletons"].append(info)
                continue
            path = anim_path if len(skels) == 1 else f"{anim_path}_{k}"
            anim = UsdSkel.Animation.Define(stage, path)
            anim.CreateJointsAttr(Vt.TokenArray([str(j) for j in joints]))
            tr, ro, sc = UsdSkel.DecomposeTransforms(Vt.Matrix4dArray(new))
            anim.CreateTranslationsAttr(tr)
            anim.CreateRotationsAttr(ro)
            anim.CreateScalesAttr(sc)
            UsdSkel.BindingAPI.Apply(skel_root_prim).CreateAnimationSourceRel().SetTargets([anim.GetPath()])
            sb = UsdSkel.BindingAPI(sp)
            if sb.GetAnimationSourceRel() and sb.GetAnimationSourceRel().GetTargets():
                sb.GetAnimationSourceRel().SetTargets([anim.GetPath()])  # a direct binding would win otherwise
            info["applied"] = True
            info["animation"] = path
            info["check"] = verify_pose(stage, skel_root_prim, sp, rep, up_world)
        except Exception as e:  # never break the scene for an optional pose
            info.update(applied=False, error=repr(e))
        result["skeletons"].append(info)
    return result


def verify_pose(stage, skel_root_prim, skel_prim, rep: dict, up_world) -> dict:
    """Re-read the POSE through UsdSkel (SkeletonQuery with the bound animation): are the elbows below the shoulders?
    Checks the USD data only, not the rendered image."""
    cache = UsdSkel.Cache()
    cache.Populate(UsdSkel.Root(skel_root_prim), Usd.TraverseInstanceProxies())
    q = cache.GetSkelQuery(UsdSkel.Skeleton(skel_prim))
    xf = q.ComputeJointSkelTransforms(Usd.TimeCode.Default())
    joints = [str(j) for j in q.GetJointOrder()]
    to_world = UsdGeom.Xformable(skel_prim).ComputeLocalToWorldTransform(Usd.TimeCode.Default())
    out = {}
    for ch in rep["changed"]:
        i, c = joints.index(ch["joint"]), joints.index(ch["child"])
        s = to_world.Transform(xf[i].ExtractTranslation())
        e = to_world.Transform(xf[c].ExtractTranslation())
        a = _unit(e - s)
        out[ch["side"]] = {"deg_from_down": round(math.degrees(math.acos(max(-1, min(1, Gf.Dot(a, -_unit(up_world)))))), 1),
                           "upper_arm_length_m": round((e - s).GetLength(), 3)}
    out["ok"] = bool(out) and all(v["deg_from_down"] < 30 for k, v in out.items() if k in ("L", "R"))
    return out
