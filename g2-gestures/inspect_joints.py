#!/usr/bin/env python3
"""Find and inspect OmniHand Pro 2025 / AGIBOT G2 assets: articulations, bodies, joints, limits, drives, mimic.

    # search folders for candidate assets (no Isaac Sim needed)
    python3 inspect_joints.py --search /geniesim_assets /workspace ~/
    # URDF (any Python, standard library only)
    python3 inspect_joints.py --asset agilink_omnihand_pro_description/urdf/omnihand_pro_right.urdf
    # USD: authored data with plain OpenUSD if available, otherwise starts Isaac Sim headless (omni_python)
    omni_python inspect_joints.py --asset /path/hand.usd
    # USD + PhysX runtime view (dof names / limits / positions after world.reset()); omni_python only
    omni_python inspect_joints.py --asset /path/hand.usd --sim
Writes JSON (default outputs/inspect_<time>.json) and prints a short verdict. Asset paths are never guessed:
only files that exist are reported.
"""
from __future__ import annotations

import argparse
import fnmatch
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from gestures_core.model import ArmModel, HandModel  # noqa: E402
from gestures_core.urdf import read_urdf_joints  # noqa: E402

PATTERNS = ["*omnihand*pro*", "*omnihand_pro*", "*o12*", "*OmniHand*", "*G2*", "*g2_*", "robot_fix*"]
EXTS = (".usd", ".usda", ".usdc", ".urdf")


def search(dirs: list[str], max_depth: int = 7, limit: int = 300) -> list[str]:
    found = []
    for d in dirs:
        d = os.path.expanduser(d)
        if not os.path.isdir(d):
            continue
        base = d.rstrip("/").count(os.sep)
        for root, subdirs, files in os.walk(d):
            if root.count(os.sep) - base >= max_depth:
                subdirs[:] = []
            subdirs[:] = [s for s in subdirs if not s.startswith(".") and s not in ("node_modules", "__pycache__", "outputs")]
            for f in files:
                if f.lower().endswith(EXTS) and any(fnmatch.fnmatch(f.lower(), p.lower()) for p in PATTERNS):
                    found.append(os.path.join(root, f))
                    if len(found) >= limit:
                        return found
    return found


def inspect_urdf(path: str) -> dict:
    hm, am = HandModel(), ArmModel()
    joints = read_urdf_joints(path)
    rep = {"asset": path, "format": "urdf", "joints": joints, "matched": {}, "unmatched": []}
    for j in joints:
        if j["type"] == "fixed":
            continue
        hit = hm.split(j["name"]) or am.split(j["name"])
        if hit:
            kind = "hand_passive" if hm.split(j["name"]) and hm.is_passive(hit[1]) else ("hand_active" if hm.split(j["name"]) else "arm")
            rep["matched"][j["name"]] = {"side": hit[0], "neutral": hit[1], "kind": kind,
                                         "mimic": j["mimic"], "lower": j["lower"], "upper": j["upper"]}
        else:
            rep["unmatched"].append(j["name"])
    rep["findings"] = [f"{len([m for m in rep['matched'].values() if m['kind'] == 'hand_active'])} active and "
                       f"{len([m for m in rep['matched'].values() if m['kind'] == 'hand_passive'])} passive OmniHand joints, "
                       f"{len([m for m in rep['matched'].values() if m['kind'] == 'arm'])} G2 arm joints",
                       "URDF: no drives / articulation root until imported into Isaac Sim (File > Import or the "
                       "URDF importer); mimic tags become PhysX mimic joints unless 'Ignore Mimic' is ticked"]
    return rep


def inspect_usd(path: str, sim: bool) -> dict:
    app = None
    try:
        if sim:
            raise ImportError("runtime inspection requested")
        from pxr import Usd  # noqa: F401  (plain OpenUSD, or Isaac's if already importable)
    except ImportError:
        from isaacsim import SimulationApp
        app = SimulationApp({"headless": True})
    from pxr import Usd

    from gestures_core.usd_inspect import classify, inspect_stage, verdict
    hm, am = HandModel(), ArmModel()
    if sim:
        import omni.usd
        from isaacsim.core.api.world import World

        from gestures_core import isaac_rig
        world = World(stage_units_in_meters=1.0)
        isaac_rig.reference_usd(path, "/World/Asset")
        for _ in range(10):
            app.update()
        stage = omni.usd.get_context().get_stage()
    else:
        stage = Usd.Stage.Open(path)
    rep = inspect_stage(stage, "/World/Asset" if sim else "/")
    cls = classify(rep, hm, am)
    out = {"asset": path, "format": "usd", "usd": rep, "classified": cls, "findings": verdict(rep, cls, hm)}
    if sim and rep["articulation_roots"]:
        from gestures_core import isaac_rig
        rig = isaac_rig.Rig(world, rep["articulation_roots"][0], "inspect")
        world.reset()
        rig.post_reset()
        out["runtime"] = {"dof_names": rig.names, "limits_rad": rig.limits(), "positions_rad": rig.positions()}
    if app is not None:
        app.close()
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--search", nargs="*", help="folders to search for candidate assets")
    ap.add_argument("--asset", help="USD or URDF file to inspect")
    ap.add_argument("--sim", action="store_true", help="USD: also read the PhysX articulation (omni_python)")
    ap.add_argument("--out", default="")
    a = ap.parse_args()
    if a.search is None and not a.asset:
        ap.print_help()
        return 2
    result = {"time": time.strftime("%Y-%m-%d %H:%M:%S")}
    if a.search is not None:
        dirs = a.search or ["/geniesim_assets", "/workspace", "~"]
        result["search"] = {"dirs": dirs, "found": search(dirs)}
        print(f"candidate assets in {dirs}:")
        for f in result["search"]["found"]:
            print("  ", f)
        if not result["search"]["found"]:
            print("   none found (see GESTURE_TUTORIAL.md section 1: get the official URDF)")
    if a.asset:
        if not os.path.exists(a.asset):
            print(f"asset not found: {a.asset}")
            return 3
        rep = inspect_urdf(a.asset) if a.asset.lower().endswith(".urdf") else inspect_usd(a.asset, a.sim)
        result["inspection"] = rep
        for f in rep.get("findings", []):
            print("finding:", f)
    out = a.out or os.path.join(HERE, "outputs", time.strftime("inspect_%Y%m%d_%H%M%S.json"))
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(result, fh, indent=1, default=str)
    print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
