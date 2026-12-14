#!/usr/bin/env python3
"""Rebuild models/omnihand_pro_2025.json from the official URDFs (reproducible; standard library only).

    git clone https://github.com/AgibotTech/agilink_omnihand_pro_description
    python tools/build_model_from_urdf.py agilink_omnihand_pro_description [--commit 73e348e]

Joint names, limits, velocities, efforts, axes and mimic couplings come from urdf/omnihand_pro_{right,left}.urdf.
SDK limits come from agilink_omnihand_sdk doc/en/API_PYTHON_O12.md ("Joint Angle I/O Order", right hand) and are
typed in below. Mirror signs were derived by forward kinematics of both official URDFs (see GESTURE_TUTORIAL.md,
"Left / right"): the left hand is the right hand mirrored in Y; roll/abduction joints flip sign, flexion joints keep it.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from gestures_core.urdf import read_urdf_joints  # noqa: E402

ACTIVE_ORDER = ["thumb_roll", "thumb_abad", "thumb_mcp", "thumb_pip", "index_abad", "index_mcp", "index_pip",
                "middle_abad", "middle_mcp", "middle_pip", "ring_mcp", "pinky_mcp"]   # SDK I/O order 1..12
SDK_RIGHT = {  # API_PYTHON_O12.md, right hand, radians
    "thumb_roll": (0.0, 0.9424777960769379), "thumb_abad": (-1.387536755335492, 0.0),
    "thumb_mcp": (-0.8272860654453121, 0.0), "thumb_pip": (-1.2915436464758039, 0.0),
    "index_abad": (-0.2617993877991494, 0.2617993877991494), "index_mcp": (0.0, 1.3526301702956054),
    "index_pip": (0.0, 1.530653753999027), "middle_abad": (-0.2617993877991494, 0.2617993877991494),
    "middle_mcp": (0.0, 1.3578661580515883), "middle_pip": (0.0, 1.8151424220741028),
    "ring_mcp": (0.0, 1.53588974175501), "pinky_mcp": (0.0, 1.53588974175501)}
MIRROR = {"thumb_roll": -1, "thumb_abad": -1, "index_abad": -1, "middle_abad": -1}   # others +1 (FK-verified)


def neutral(name: str) -> str:
    return name[2:].replace("_joint", "")


def main() -> None:
    repo = Path(sys.argv[1])
    commit = sys.argv[sys.argv.index("--commit") + 1] if "--commit" in sys.argv else "unknown"
    R = {j["name"]: j for j in read_urdf_joints(str(repo / "urdf" / "omnihand_pro_right.urdf"))}
    L = {j["name"]: j for j in read_urdf_joints(str(repo / "urdf" / "omnihand_pro_left.urdf"))}
    active, passive = {}, {}
    for n, j in R.items():
        if j["type"] != "revolute":
            continue
        k = neutral(n)
        jl = L["L" + n[1:]]
        if j["mimic"]:
            passive[k] = {"mimic_of": neutral(j["mimic"]["joint"]), "multiplier": j["mimic"]["multiplier"],
                          "offset": j["mimic"]["offset"], "urdf_right": [j["lower"], j["upper"]],
                          "urdf_left": [jl["lower"], jl["upper"]], "velocity": j["velocity"]}
            continue
        sign = MIRROR.get(k, 1)
        assert [jl["lower"], jl["upper"]] == sorted([sign * j["lower"], sign * j["upper"]]), f"{k}: left limits are not the mirrored right limits"
        active[k] = {"index": ACTIVE_ORDER.index(k) + 1, "urdf_right": [j["lower"], j["upper"]],
                     "urdf_left": [jl["lower"], jl["upper"]], "sdk_right": list(SDK_RIGHT[k]),
                     "velocity": j["velocity"], "effort": j["effort"], "axis_right": j["axis"],
                     "mirror_sign": sign}
    model = {
        "model": "omnihand_pro_2025", "alias": "O12",
        "sources": {
            "urdf": f"https://github.com/AgibotTech/agilink_omnihand_pro_description (Apache-2.0) commit {commit}, urdf/omnihand_pro_*.urdf",
            "sdk_limits": "https://github.com/AgibotTech/agilink_omnihand_sdk doc/en/API_PYTHON_O12.md (Joint Angle I/O Order)",
            "mirror": "forward kinematics of both official URDFs (left = right mirrored in Y)"},
        "units": "rad",
        "name_pattern": {"right": "R_{name}_joint", "left": "L_{name}_joint"},
        "active_order": ACTIVE_ORDER,
        "active": {k: active[k] for k in ACTIVE_ORDER},
        "passive": passive,
        "note": "URDF limits are tighter than the SDK table for several joints; validation uses the intersection, "
                "and at run time the limits of the loaded articulation.",
    }
    out = Path(__file__).resolve().parent.parent / "models" / "omnihand_pro_2025.json"
    out.write_text(json.dumps(model, indent=1), encoding="utf-8")
    print(f"wrote {out}: {len(active)} active, {len(passive)} passive joints")


if __name__ == "__main__":
    main()
