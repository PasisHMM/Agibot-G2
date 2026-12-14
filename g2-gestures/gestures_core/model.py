"""Joint models: OmniHand Pro 2025 (O12) hand and the G2 arm. Standard library only.

Gesture files use side-neutral joint names ("index_mcp") in the RIGHT-hand convention. The left hand is the right
hand mirrored in Y (official URDFs): joints with mirror_sign -1 (thumb roll / abduction, finger abduction) change
sign, flexion joints keep it. Names on the asset: R_<name>_joint / L_<name>_joint.
"""
from __future__ import annotations

import json
from pathlib import Path

MODELS = Path(__file__).resolve().parent.parent / "models"
SIDES = ("right", "left")


class ModelError(ValueError):
    pass


def _interval(a, b):
    lo, hi = max(a[0], b[0]), min(a[1], b[1])
    if lo > hi:
        raise ModelError(f"empty limit intersection {a} / {b}")
    return [lo, hi]


class HandModel:
    def __init__(self, path: str | Path | None = None):
        self.data = json.loads(Path(path or MODELS / "omnihand_pro_2025.json").read_text(encoding="utf-8"))
        self.name = self.data["model"]
        self.active = self.data["active"]
        self.passive = self.data["passive"]
        self.order = self.data["active_order"]

    # ------------------------------------------------------------ names
    def joint_name(self, neutral: str, side: str) -> str:
        if side not in SIDES:
            raise ModelError(f"side must be right or left, not {side!r}")
        return self.data["name_pattern"][side].format(name=neutral)

    def split(self, joint_name: str):
        """'R_index_mcp_joint' -> ('right', 'index_mcp'); also accepts asset paths ending in that name."""
        leaf = joint_name.split("/")[-1].split("|")[-1]      # also "articulation|joint" qualified ids
        for side in SIDES:
            pre, suf = self.data["name_pattern"][side].split("{name}")
            if leaf.startswith(pre) and leaf.endswith(suf):
                n = leaf[len(pre):len(leaf) - len(suf)]
                if n in self.active or n in self.passive:
                    return side, n
        return None

    def is_passive(self, neutral: str) -> bool:
        return neutral in self.passive

    # ------------------------------------------------------------ limits
    def limits(self, neutral: str, side: str, which: str = "safe") -> list[float]:
        """'urdf', 'sdk' or 'safe' (= intersection) limits of an ACTIVE joint for that side [rad]."""
        a = self.active[neutral]
        urdf = a["urdf_right"] if side == "right" else a["urdf_left"]
        s = a["sdk_right"]
        sdk = s if side == "right" else sorted([a["mirror_sign"] * s[0], a["mirror_sign"] * s[1]])
        if which == "urdf":
            return list(urdf)
        if which == "sdk":
            return list(sdk)
        return _interval(urdf, sdk)

    def velocity(self, neutral: str) -> float:
        return float(self.active[neutral]["velocity"]) if neutral in self.active else float(self.passive[neutral]["velocity"])

    # ------------------------------------------------------------ mirroring
    def to_side(self, right_values: dict, side: str) -> dict:
        """Right-convention values -> values for `side` (same keys)."""
        if side == "right":
            return dict(right_values)
        return {k: self.active[k]["mirror_sign"] * v for k, v in right_values.items()}

    def to_right(self, side_values: dict, side: str) -> dict:
        return self.to_side(side_values, side)   # mirror signs are +-1: the mapping is its own inverse

    # ------------------------------------------------------------ coupling
    def passive_targets(self, active_side_values: dict) -> dict:
        """Passive (mimic) joint values from active ones, as in the URDF <mimic> tags (same for both sides)."""
        out = {}
        for k, p in self.passive.items():
            if p["mimic_of"] in active_side_values:
                out[k] = p["multiplier"] * active_side_values[p["mimic_of"]] + p["offset"]
        return out


class ArmModel:
    def __init__(self, path: str | Path | None = None):
        self.data = json.loads(Path(path or MODELS / "g2_arm.json").read_text(encoding="utf-8"))
        self.name = self.data["model"]
        self.arms = self.data["arms"]

    def joint_name(self, neutral: str, side: str) -> str:
        try:
            return self.arms[side][neutral]["name"]
        except KeyError as e:
            raise ModelError(f"no {side} arm joint {neutral!r}") from e

    def split(self, joint_name: str):
        leaf = joint_name.split("/")[-1].split("|")[-1]
        for side, joints in self.arms.items():
            for n, j in joints.items():
                if j["name"] == leaf:
                    return side, n
        return None

    def limits(self, neutral: str, side: str, which: str = "safe") -> list[float]:
        return list(self.arms[side][neutral]["limits"])

    def velocity(self, neutral: str, side: str = "right") -> float:
        return float(self.arms[side][neutral]["velocity"])
