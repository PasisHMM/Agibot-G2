"""Read articulations, bodies, joints, limits, drives and mimic couplings from a USD stage (needs only `pxr`).

Works inside Isaac Sim (omni_python) and with plain OpenUSD (`pip install usd-core`) on any computer. Nothing is
simulated: values are the AUTHORED ones. Revolute limits are authored in DEGREES in USD; the report gives both.
"""
from __future__ import annotations

import math

from pxr import Usd, UsdPhysics


def _rel_targets(prim, name):
    r = prim.GetRelationship(name)
    return [str(t) for t in r.GetTargets()] if r else []


def _get(prim, name):
    a = prim.GetAttribute(name)
    return a.Get() if a and a.HasAuthoredValue() else None


def inspect_stage(stage: Usd.Stage, root: str = "/") -> dict:
    top = stage.GetPrimAtPath(root)
    prims = list(Usd.PrimRange(top, Usd.TraverseInstanceProxies())) if top else []
    out = {"articulation_roots": [], "rigid_bodies": [], "joints": [], "fixed_to_world": []}
    for p in prims:
        path = str(p.GetPath())
        if p.HasAPI(UsdPhysics.ArticulationRootAPI):
            out["articulation_roots"].append(path)
        if p.HasAPI(UsdPhysics.RigidBodyAPI):
            out["rigid_bodies"].append(path)
        if not p.IsA(UsdPhysics.Joint):
            continue
        schemas = [str(s) for s in p.GetAppliedSchemas()]
        j = {"path": path, "name": p.GetName(), "type": str(p.GetTypeName()),
             "body0": _rel_targets(p, "physics:body0"), "body1": _rel_targets(p, "physics:body1"),
             "axis": _get(p, "physics:axis"), "applied_schemas": schemas}
        if p.IsA(UsdPhysics.RevoluteJoint):
            lo, hi = _get(p, "physics:lowerLimit"), _get(p, "physics:upperLimit")
            j.update(lower_deg=lo, upper_deg=hi,
                     lower_rad=None if lo is None else math.radians(lo), upper_rad=None if hi is None else math.radians(hi))
        elif p.IsA(UsdPhysics.PrismaticJoint):
            j.update(lower=_get(p, "physics:lowerLimit"), upper=_get(p, "physics:upperLimit"))
        for kind in ("angular", "linear"):
            if f"PhysicsDriveAPI:{kind}" in schemas:
                j["drive"] = {"kind": kind, "type": _get(p, f"drive:{kind}:physics:type"),
                              "stiffness": _get(p, f"drive:{kind}:physics:stiffness"),
                              "damping": _get(p, f"drive:{kind}:physics:damping"),
                              "max_force": _get(p, f"drive:{kind}:physics:maxForce"),
                              "target_position": _get(p, f"drive:{kind}:physics:targetPosition")}
        pos = _get(p, "state:angular:physics:position")
        if pos is not None:
            j["state_position_deg"] = pos
        mimic = {a.GetName(): a.Get() for a in p.GetAttributes() if "mimic" in a.GetName().lower()}
        mimic.update({r.GetName(): [str(t) for t in r.GetTargets()] for r in p.GetRelationships()
                      if "mimic" in r.GetName().lower()})
        if mimic or any("mimic" in s.lower() for s in schemas):
            j["mimic"] = {k: (str(v) if v is not None and not isinstance(v, (int, float, list)) else v) for k, v in mimic.items()}
        if p.IsA(UsdPhysics.FixedJoint) and (not j["body0"] or not j["body1"]):
            out["fixed_to_world"].append(path)
        out["joints"].append(j)
    return out


def classify(report: dict, hand_model=None, arm_model=None) -> dict:
    """Match joint names to the official models. Active / passive (mimic) / arm / unknown."""
    res = {"hand_active": {}, "hand_passive": {}, "arm": {}, "other": [], "hands_found": set()}
    for j in report["joints"]:
        n = j["name"]
        hit = hand_model.split(n) if hand_model else None
        if hit:
            side, neutral = hit
            res["hands_found"].add(side)
            key = f"{side}:{neutral}"
            (res["hand_passive"] if hand_model.is_passive(neutral) else res["hand_active"])[key] = j["path"]
            continue
        hit = arm_model.split(n) if arm_model else None
        if hit:
            res["arm"][f"{hit[0]}:{hit[1]}"] = j["path"]
            continue
        if not j["type"].endswith("FixedJoint"):
            res["other"].append(n)
    res["hands_found"] = sorted(res["hands_found"])
    return res


def verdict(report: dict, cls: dict, hand_model=None) -> list[str]:
    """Human-readable findings: usable articulation? missing joints? passive joints without coupling?"""
    msgs = []
    if not report["articulation_roots"]:
        msgs.append("NO ArticulationRootAPI found: the asset is visual-only or needs the URDF importer "
                    "(see GESTURE_TUTORIAL.md, 'Import the URDF')")
    if not report["joints"]:
        msgs.append("NO physics joints found")
    if hand_model:
        for side in cls["hands_found"]:
            missing = [n for n in hand_model.order if f"{side}:{n}" not in cls["hand_active"]]
            if missing:
                msgs.append(f"{side} hand: active joints missing: {missing}")
            for k in [k for k in cls["hand_passive"] if k.startswith(side)]:
                j = next(x for x in report["joints"] if x["path"] == cls["hand_passive"][k])
                if "mimic" not in j:
                    msgs.append(f"{k}: passive joint without a mimic coupling in USD "
                                f"(the app can drive it from the URDF multiplier: --passive coupled)")
        if not cls["hands_found"]:
            msgs.append("no OmniHand Pro 2025 joints (R_*/L_* names of the official URDF) in this asset")
    for j in report["joints"]:
        if j["type"].endswith("RevoluteJoint") and "drive" not in j and "mimic" not in j:
            msgs.append(f"{j['name']}: revolute joint without a drive (position targets will not move it)")
    return msgs
