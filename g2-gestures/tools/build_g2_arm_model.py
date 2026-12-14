#!/usr/bin/env python3
"""Rebuild models/g2_arm.json from the official G2 arm xacro (standard library only).

    git clone https://github.com/AgibotTech/genie_sim_robot_model
    python tools/build_g2_arm_model.py genie_sim_robot_model [--commit fb6de33]

Source file: robots/genie/g2/xacro/G2.arm.crs.urdf.xacro (Apache-2.0). Joint names, axes and limits are copied.
Roles (shoulder / elbow / wrist) are NOT given in the file: they are an inference from axis and limit pattern and must
be confirmed in the simulator (inspect_joints.py + the joint sliders) before use.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROLE_GUESS = {1: "shoulder (1st)", 2: "shoulder (2nd)", 3: "upper-arm rotation", 4: "elbow",
              5: "forearm rotation", 6: "wrist (1st)", 7: "wrist (2nd)"}


def main() -> None:
    repo = Path(sys.argv[1])
    commit = sys.argv[sys.argv.index("--commit") + 1] if "--commit" in sys.argv else "unknown"
    text = (repo / "robots/genie/g2/xacro/G2.arm.crs.urdf.xacro").read_text(encoding="utf-8")
    arms = {}
    for m in re.finditer(r'<joint name="(idx(\d)(\d)_arm_([lr])_joint\d)" type="revolute">(.*?)</joint>', text, re.S):
        name, _, k, side, body = m.groups()
        ax = re.search(r'<axis\s+xyz="([^"]+)"', body)
        g = lambda a: float(re.search(a + r'="([-\d.eE]+)"', body).group(1))
        arms.setdefault("left" if side == "l" else "right", {})[f"arm_joint{k}"] = {
            "name": name, "axis": [float(v) for v in ax.group(1).split()] if ax else None,
            "limits": [g("lower"), g("upper")], "velocity": g("velocity"), "effort": g("effort"),
            "role_guess": ROLE_GUESS[int(k)]}
    model = {"model": "g2_arm", "units": "rad",
             "source": f"https://github.com/AgibotTech/genie_sim_robot_model (Apache-2.0) commit {commit}, "
                       "robots/genie/g2/xacro/G2.arm.crs.urdf.xacro",
             "note": "The official G2 descriptions use OmniPicker / SwiftPicker / Wuji end effectors; none includes "
                     "OmniHand Pro 2025. Roles are guesses; directions of motion are unverified.",
             "arms": arms}
    out = Path(__file__).resolve().parent.parent / "models" / "g2_arm.json"
    out.write_text(json.dumps(model, indent=1), encoding="utf-8")
    print(f"wrote {out}: " + ", ".join(f"{s}: {len(v)} joints" for s, v in arms.items()))


if __name__ == "__main__":
    main()
