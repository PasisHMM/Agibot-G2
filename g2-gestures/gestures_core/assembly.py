"""Compose G2 + two OmniHand Pro 2025 in a NEW stage with USD + UsdPhysics only (pxr; testable with usd-core).

Strategy (same idea as Isaac Sim's Robot Assembler, docs 5.1 "Assemble Robots": "combine two USD assets together by
a physically simulated fixed joint", removing the attached asset's Articulation Root and disabling its root joint to
the world):
  * the robot and both hands are REFERENCED (original files are never edited; all changes are overrides in the new
    stage's root layer);
  * every OmniPicker body downstream of the wrist link (found through the joints' body0 -> body1 graph) and the joints
    touching them are deactivated (SetActive(False)) - only in the new stage;
  * each hand root is placed at  wrist_world x offset  (offset = translation + URDF-style rpy from the config);
  * a UsdPhysics.FixedJoint connects wrist link (body0) and hand base body (body1); localPos0/localRot0 are the hand
    base pose in the wrist frame, localPos1/localRot1 identity;
  * articulation "single": the hands' ArticulationRootAPI is removed and their world root joint deactivated, so PhysX
    builds ONE articulation (robot + hands); "multi": hands keep their own roots and the attachment joint gets
    physics:excludeFromArticulation = True (PhysX docs: "connect a swappable manipulator to a robot arm, i.e. to
    connect two articulations to each other using a fixed joint");
  * collisions between the wrist link and the hand base are filtered (UsdPhysics.FilteredPairsAPI), like the Robot
    Assembler's collision masking of the two mated bodies. All other collisions stay on.
Nothing here proves the physics works: that is checked in the simulator (robot_omnihand_app.py, "verify").
"""
from __future__ import annotations

import math
import re

from pxr import Gf, Sdf, Usd, UsdGeom, UsdPhysics

VISUAL_ONLY = "VISUAL ASSEMBLY ONLY — PHYSICS NOT VERIFIED"


# --------------------------------------------------------------------------- transforms
def rpy_rotation(rpy_deg) -> Gf.Rotation:
    """URDF-style roll, pitch, yaw (degrees): about fixed X, then Y, then Z."""
    r, p, y = rpy_deg
    return Gf.Rotation(Gf.Vec3d(1, 0, 0), r) * Gf.Rotation(Gf.Vec3d(0, 1, 0), p) * Gf.Rotation(Gf.Vec3d(0, 0, 1), y)


def offset_matrix(translation, rpy_deg) -> Gf.Matrix4d:
    m = Gf.Matrix4d(1.0)
    m.SetRotate(rpy_rotation(rpy_deg))
    m.SetTranslateOnly(Gf.Vec3d(*translation))
    return m


def world(prim) -> Gf.Matrix4d:
    return UsdGeom.Xformable(prim).ComputeLocalToWorldTransform(Usd.TimeCode.Default())


def relative_pose(child_world: Gf.Matrix4d, parent_world: Gf.Matrix4d):
    """(translation Vec3f, rotation Quatf) of child in the parent's frame (scale removed)."""
    rel = child_world * parent_world.GetInverse()
    t = Gf.Transform()
    t.SetMatrix(rel)
    q = t.GetRotation().GetQuat()
    return Gf.Vec3f(t.GetTranslation()), Gf.Quatf(q.GetReal(), Gf.Vec3f(q.GetImaginary()))


def set_world_pose(prim, target_world: Gf.Matrix4d) -> None:
    """Author a single transform op so that the prim's world transform becomes target_world."""
    parent = prim.GetParent()
    pw = world(parent) if parent and parent.IsA(UsdGeom.Xformable) else Gf.Matrix4d(1.0)
    xf = UsdGeom.Xformable(prim)
    xf.ClearXformOpOrder()
    xf.AddTransformOp().Set(target_world * pw.GetInverse())


# --------------------------------------------------------------------------- inspection helpers
def joints_under(prim) -> list:
    return [p for p in Usd.PrimRange(prim, Usd.TraverseInstanceProxies()) if p.IsA(UsdPhysics.Joint)]


def bodies_under(prim) -> list:
    return [p for p in Usd.PrimRange(prim, Usd.TraverseInstanceProxies()) if p.HasAPI(UsdPhysics.RigidBodyAPI)]


def _targets(j, which):
    r = UsdPhysics.Joint(j).GetBody0Rel() if which == 0 else UsdPhysics.Joint(j).GetBody1Rel()
    return [str(t) for t in r.GetTargets()]


def find_wrist(robot_prim, side: str, explicit: str = "auto") -> str:
    """The arm end link of `side`. Official G2 names: arm_l_end_link / arm_r_end_link (fixed to arm_*_link7).
    Fallback: the body1 of the 7th arm joint (idx27_arm_l_joint7 / idx67_arm_r_joint7)."""
    st = robot_prim.GetStage()
    if explicit and explicit != "auto":
        return explicit if st.GetPrimAtPath(explicit) else ""
    s = "l" if side == "left" else "r"
    for p in Usd.PrimRange(robot_prim, Usd.TraverseInstanceProxies()):
        if p.GetName() == f"arm_{s}_end_link":
            return str(p.GetPath())
    for j in joints_under(robot_prim):
        if re.fullmatch(rf"idx\d\d_arm_{s}_joint7", j.GetName()):
            b1 = _targets(j, 1)
            if b1:
                return b1[0]
    return ""


def downstream_bodies(robot_prim, start: str) -> tuple[list[str], list[str]]:
    """Bodies reachable from `start` through joints body0 -> body1 (excluding `start`) and the joints used."""
    edges = {}
    for j in joints_under(robot_prim):
        b0, b1 = _targets(j, 0), _targets(j, 1)
        if b0 and b1:
            edges.setdefault(b0[0], []).append((b1[0], str(j.GetPath())))
    seen, joints, todo = set(), [], [start]
    while todo:
        cur = todo.pop()
        for nxt, jp in edges.get(cur, []):
            joints.append(jp)
            if nxt not in seen and nxt != start:
                seen.add(nxt)
                todo.append(nxt)
    return sorted(seen), sorted(set(joints))


def hand_base_body(hand_prim) -> str:
    """The hand's base body: the body that is never a joint's body1 inside the hand (palm / base_link)."""
    bodies = [str(b.GetPath()) for b in bodies_under(hand_prim)]
    children = {t for j in joints_under(hand_prim) for t in _targets(j, 1)}
    roots = [b for b in bodies if b not in children]
    for name in ("base_link", "palm"):
        for b in roots:
            if b.rsplit("/", 1)[-1].lower().endswith(name):
                return b
    return roots[0] if roots else (bodies[0] if bodies else "")


def world_root_joints(prim) -> list[str]:
    """Joints that tie an asset to the world (one body target empty)."""
    out = []
    for j in joints_under(prim):
        if bool(_targets(j, 0)) != bool(_targets(j, 1)):
            out.append(str(j.GetPath()))
    return out


# --------------------------------------------------------------------------- compose
def compose(stage: Usd.Stage, cfg: dict, robot_asset: str = "", hand_assets: dict | None = None,
            hand_prims: dict | None = None, robot_prim_path: str = "/World/G2") -> dict:
    """Build the assembly. hand_assets: {'left': usd path, ...} to reference, or hand_prims: {'left': existing prim path
    (e.g. a URDF imported into this stage)}. Returns a report; never raises for a missing piece (status says it)."""
    rep = {"robot_prim": robot_prim_path, "hands": {}, "removed": {"bodies": [], "joints": []}, "warnings": [],
           "articulation": cfg.get("articulation", "single")}
    UsdGeom.Xform.Define(stage, "/World")
    robot = stage.GetPrimAtPath(robot_prim_path)
    if robot_asset:
        robot = stage.DefinePrim(robot_prim_path, "Xform")
        robot.GetReferences().AddReference(robot_asset)
    if not robot or not robot.IsValid():
        rep["status"] = "FAILED: robot prim missing"
        return rep
    robot_roots = [str(p.GetPath()) for p in Usd.PrimRange(robot, Usd.TraverseInstanceProxies())
                   if p.HasAPI(UsdPhysics.ArticulationRootAPI)]
    rep["robot_articulation_roots"] = robot_roots
    if not robot_roots:
        rep["warnings"].append("robot has no ArticulationRootAPI: arms cannot be driven")
    multi = rep["articulation"] == "multi"
    physical = True
    for side in ("left", "right"):
        h = cfg["hands"][side]
        info = {"config": {k: h[k] for k in ("translation", "rotation_rpy_deg", "wrist_link")}}
        rep["hands"][side] = info
        wrist = find_wrist(robot, side, h.get("wrist_link", "auto"))
        info["wrist_link"] = wrist
        if not wrist:
            info["status"] = "FAILED: wrist link not found (set hands.%s.wrist_link)" % side
            physical = False
            continue
        wrist_prim = stage.GetPrimAtPath(wrist)
        # 1. remove the gripper downstream of the wrist (overrides only)
        if cfg.get("remove_grippers", True):
            bodies, joints = downstream_bodies(robot, wrist)
            rx = re.compile(cfg.get("gripper_name_regex", "gripper|picker"), re.I)
            tok = re.compile(rf"(^|_){'l' if side == 'left' else 'r'}(_|$)")
            for p in Usd.PrimRange(robot, Usd.TraverseInstanceProxies()):
                pth = str(p.GetPath())
                if not (rx.search(p.GetName()) and tok.search(p.GetName())):
                    continue
                if p.IsA(UsdPhysics.Joint):
                    if pth not in joints:
                        joints.append(pth)
                elif pth not in bodies and not any(pth.startswith(b + "/") for b in bodies):
                    bodies.append(pth)
            for path in joints + bodies:
                pr = stage.GetPrimAtPath(path)
                if pr and pr.IsValid() and not pr.IsInstanceProxy():
                    pr.SetActive(False)
                elif pr and pr.IsInstanceProxy():
                    rep["warnings"].append(f"{path} is an instance proxy: cannot deactivate (de-instance its ancestor)")
            rep["removed"]["bodies"] += bodies
            rep["removed"]["joints"] += joints
            info["gripper_removed"] = {"bodies": len(bodies), "joints": len(joints)}
        # 2. the hand
        hp = f"/World/OmniHand_{side.capitalize()}"
        if hand_assets and hand_assets.get(side):
            hand = stage.DefinePrim(hp, "Xform")
            hand.GetReferences().AddReference(hand_assets[side])
        elif hand_prims and hand_prims.get(side):
            hp = hand_prims[side]
            hand = stage.GetPrimAtPath(hp)
        else:
            info["status"] = "FAILED: no hand asset"
            physical = False
            continue
        info["hand_prim"] = hp
        target = offset_matrix(h["translation"], h["rotation_rpy_deg"]) * world(wrist_prim)
        set_world_pose(hand, target)
        base = hand_base_body(hand)
        info["hand_base_body"] = base
        hand_roots = [str(p.GetPath()) for p in Usd.PrimRange(hand, Usd.TraverseInstanceProxies())
                      if p.HasAPI(UsdPhysics.ArticulationRootAPI)]
        info["hand_articulation_roots"] = hand_roots
        for jp in world_root_joints(hand):            # the hand must hang on the wrist, not on the world
            stage.GetPrimAtPath(jp).SetActive(False)
            info.setdefault("disabled_world_joints", []).append(jp)
        if not base:
            info["status"] = VISUAL_ONLY + " (hand has no rigid bodies: placed visually, no joint)"
            physical = False
            continue
        if not multi:
            for r in hand_roots:
                stage.GetPrimAtPath(r).RemoveAPI(UsdPhysics.ArticulationRootAPI)
        # 3. fixed joint wrist -> hand base
        jpath = f"/World/Assembly/{side}_hand_attach"
        UsdGeom.Scope.Define(stage, "/World/Assembly")
        fj = UsdPhysics.FixedJoint.Define(stage, jpath)
        fj.CreateBody0Rel().SetTargets([Sdf.Path(wrist)])
        fj.CreateBody1Rel().SetTargets([Sdf.Path(base)])
        p0, r0 = relative_pose(world(stage.GetPrimAtPath(base)), world(wrist_prim))
        fj.CreateLocalPos0Attr(p0)
        fj.CreateLocalRot0Attr(r0)
        fj.CreateLocalPos1Attr(Gf.Vec3f(0, 0, 0))
        fj.CreateLocalRot1Attr(Gf.Quatf(1, 0, 0, 0))
        if multi:
            fj.CreateExcludeFromArticulationAttr(True)
        if cfg.get("filter_hand_wrist_collisions", True):
            UsdPhysics.FilteredPairsAPI.Apply(wrist_prim).CreateFilteredPairsRel().AddTarget(Sdf.Path(base))
        info.update(attach_joint=jpath, local_pos0=list(p0), local_rot0=[r0.GetReal(), *r0.GetImaginary()],
                    status="attached with a fixed joint (" + ("one articulation" if not multi else
                                                              "separate articulation, joint excluded") + ")")
    rep["status"] = ("ASSEMBLED — PHYSICS NOT YET VERIFIED IN THE SIMULATOR" if physical
                     else VISUAL_ONLY if any("VISUAL" in rep["hands"][s].get("status", "") for s in rep["hands"])
                     else "INCOMPLETE")
    return rep


def check_assembly(stage: Usd.Stage, rep: dict) -> list[str]:
    """Static checks after composing: one articulation root (single mode), attach joints valid, grippers inactive."""
    out = []
    roots = [str(p.GetPath()) for p in stage.Traverse() if p.HasAPI(UsdPhysics.ArticulationRootAPI)]
    if rep.get("articulation") == "single" and len(roots) != 1:
        out.append(f"expected 1 articulation root in single mode, found {roots}")
    for side, h in rep.get("hands", {}).items():
        j = stage.GetPrimAtPath(h.get("attach_joint", "")) if h.get("attach_joint") else None
        if not j:
            out.append(f"{side}: no attachment joint")
            continue
        for t in _targets(j, 0) + _targets(j, 1):
            p = stage.GetPrimAtPath(t)
            if not p or not p.IsActive():
                out.append(f"{side}: attachment joint target {t} missing or inactive")
    for b in rep.get("removed", {}).get("bodies", []):
        p = stage.GetPrimAtPath(b)
        if p and p.IsActive():
            out.append(f"gripper prim still active: {b}")
    return out


def angle_between_deg(qa: Gf.Quatd, qb: Gf.Quatd) -> float:
    d = abs(Gf.Dot(qa.GetNormalized(), qb.GetNormalized()))
    return math.degrees(2 * math.acos(min(1.0, d)))


def recalibrate(stage: Usd.Stage, rep: dict, side: str, translation, rpy_deg) -> dict:
    """Move one hand to a new mount offset and update its attachment joint frame. Only while physics is NOT running
    (--assemble-only): changing rigid-body attachments during simulation is not done."""
    h = rep["hands"][side]
    wrist = stage.GetPrimAtPath(h["wrist_link"])
    hand = stage.GetPrimAtPath(h["hand_prim"])
    set_world_pose(hand, offset_matrix(translation, rpy_deg) * world(wrist))
    if h.get("attach_joint") and h.get("hand_base_body"):
        fj = UsdPhysics.FixedJoint(stage.GetPrimAtPath(h["attach_joint"]))
        p0, r0 = relative_pose(world(stage.GetPrimAtPath(h["hand_base_body"])), world(wrist))
        fj.GetLocalPos0Attr().Set(p0)
        fj.GetLocalRot0Attr().Set(r0)
        h.update(local_pos0=list(p0), local_rot0=[r0.GetReal(), *r0.GetImaginary()])
    h["config"].update(translation=list(translation), rotation_rpy_deg=list(rpy_deg))
    return h
