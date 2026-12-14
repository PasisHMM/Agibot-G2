#!/usr/bin/env python3
"""Extract the OFFICIAL OmniHand Pro 2025 gesture presets from the AgiBot SDK solver into gesture files.

Runs offline (pure kinematics, no hand connected) on Linux x86_64 / aarch64 with the SDK wheel installed:
    git clone https://github.com/AgibotTech/agilink_omnihand_sdk
    python3 -m venv /tmp/oh && /tmp/oh/bin/pip install agilink_omnihand_sdk/linux/x64/python/omnihand-1.1.13-cp3XX-*.whl
    /tmp/oh/bin/python g2-gestures/tools/extract_official_presets.py
Writes g2-gestures/gestures/hand/official_<name>.json (source "official_solver") for PAPER, FIST, OK, PACK, ALL_ZERO
using OmniHandPro2025Solver.set_hand_gesture() -> convert_actuator_to_joint() (documented in
doc/en/API_KINEMATICS_PYTHON_O12.md). The SDK is used here only as a calculator; the simulator never imports it.
"""
import json
import sys
from pathlib import Path

ORDER = ["thumb_roll", "thumb_abad", "thumb_mcp", "thumb_pip", "index_abad", "index_mcp", "index_pip",
         "middle_abad", "middle_mcp", "middle_pip", "ring_mcp", "pinky_mcp"]   # SDK joint I/O order


def main():
    try:
        import omnihand
        from omnihand import OmniHandPro2025Gesture as G
        from omnihand.omnihand_pro_2025 import OmniHandPro2025Solver
    except ImportError as e:
        sys.exit(f"omnihand SDK wheel not installed ({e})")
    out = Path(__file__).resolve().parent.parent / "gestures" / "hand"
    solver = OmniHandPro2025Solver(is_left_hand=False)
    for attr in [n for n in dir(G) if n.startswith("OMNIHAND_PRO_2025_GESTURE_")]:
        name = attr.replace("OMNIHAND_PRO_2025_GESTURE_", "").lower()
        act = list(solver.set_hand_gesture(getattr(G, attr)))
        q = list(solver.convert_actuator_to_joint(act))
        if len(q) != 12:
            print(f"skip {name}: {len(q)} joint values")
            continue
        g = {"name": f"official_{name}", "model": "omnihand_pro_2025", "hands": ["right", "left"],
             "convention": "right", "units": "rad", "source": "official_solver",
             "status": "unverified_in_sim",
             "description": f"AgiBot SDK preset {attr} (omnihand {getattr(omnihand, '__version__', '?')}), "
                            f"actuator input {act}",
             "keyframes": [{"joints": {k: round(float(v), 5) for k, v in zip(ORDER, q)}, "duration_s": 1.0, "hold_s": 0.0}]}
        p = out / f"official_{name}.json"
        p.write_text(json.dumps(g, indent=1), encoding="utf-8")
        print(f"wrote {p}: {g['keyframes'][0]['joints']}")


if __name__ == "__main__":
    main()
