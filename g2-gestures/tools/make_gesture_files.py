#!/usr/bin/env python3
"""Write the built-in gesture files (gestures/hand/*.json, gestures/robot/*.json). Re-run after editing values.

Values are EXPERIMENTAL proposals (source "experimental"): chosen inside the official OmniHand Pro 2025 joint
limits (URDF  SDK) using the official URDF kinematics (which direction each joint moves). They are not the
official SDK presets (those are compiled into the SDK solver; see tools/extract_official_presets.py).
"""
import json
from pathlib import Path

D = Path(__file__).resolve().parent.parent / "gestures"
OPEN = dict(thumb_roll=0.0, thumb_abad=0.0, thumb_mcp=0.0, thumb_pip=0.0, index_abad=0.0, index_mcp=0.0,
            index_pip=0.0, middle_abad=0.0, middle_mcp=0.0, middle_pip=0.0, ring_mcp=0.0, pinky_mcp=0.0)
CURL = dict(index_abad=0.0, index_mcp=1.25, index_pip=1.35, middle_abad=0.0, middle_mcp=1.25, middle_pip=1.55,
            ring_mcp=1.30, pinky_mcp=1.30)
THUMB_OVER = dict(thumb_roll=0.60, thumb_abad=-0.55, thumb_mcp=-0.45, thumb_pip=-0.90)
THUMB_UP = dict(thumb_roll=0.0, thumb_abad=0.0, thumb_mcp=0.0, thumb_pip=0.0)


def kf(joints, d=1.0, h=0.0):
    return {"joints": joints, "duration_s": d, "hold_s": h}


def hand(name, desc, keyframes):
    return {"name": name, "description": desc, "model": "omnihand_pro_2025", "hands": ["right", "left"],
            "convention": "right", "units": "rad", "source": "experimental", "status": "unverified",
            "keyframes": keyframes}


def m(*ds):
    out = {}
    for d in ds:
        out.update(d)
    return out


HAND = [
    hand("open", "Open hand: all 12 active joints at 0 (URDF zero pose, fingers straight).", [kf(OPEN, 1.0)]),
    hand("relaxed", "Relaxed hand: all fingers slightly bent.",
         [kf(dict(thumb_roll=0.15, thumb_abad=-0.20, thumb_mcp=-0.10, thumb_pip=-0.20, index_abad=0.0, index_mcp=0.25,
                  index_pip=0.30, middle_abad=0.0, middle_mcp=0.30, middle_pip=0.35, ring_mcp=0.35, pinky_mcp=0.40), 1.0)]),
    hand("fist", "Closed fist: fingers curl first, then the thumb wraps over them (avoids thumb-finger collision).",
         [kf(m(THUMB_UP, CURL), 0.8), kf(THUMB_OVER, 0.6)]),
    hand("thumbs_up", "Thumbs up: four fingers curled, thumb straight.", [kf(m(THUMB_UP, CURL), 1.0)]),
    hand("peace", "Peace sign: index and middle straight and spread (V), ring and pinky curled, thumb over them.",
         [kf(m(dict(index_abad=-0.20, index_mcp=0.0, index_pip=0.0, middle_abad=0.20, middle_mcp=0.0, middle_pip=0.0,
                    ring_mcp=1.30, pinky_mcp=1.30), THUMB_UP), 0.8),
          kf(dict(thumb_roll=0.55, thumb_abad=-0.70, thumb_mcp=-0.35, thumb_pip=-0.80), 0.6)]),
    hand("pointing", "Pointing: index straight, other fingers curled, thumb over the middle finger.",
         [kf(m(CURL, dict(index_mcp=0.0, index_pip=0.0), THUMB_UP), 0.8), kf(THUMB_OVER, 0.6)]),
    hand("pinch", "Pinch: thumb tip towards the index tip, other fingers nearly straight.",
         [kf(dict(thumb_roll=0.60, thumb_abad=-0.75, thumb_mcp=-0.25, thumb_pip=-0.45, index_abad=0.0, index_mcp=0.75,
                  index_pip=0.55, middle_abad=0.0, middle_mcp=0.20, middle_pip=0.20, ring_mcp=0.20, pinky_mcp=0.20), 1.2)]),
    hand("ok", "OK sign: thumb and index form a ring, the other three fingers straight.",
         [kf(dict(thumb_roll=0.65, thumb_abad=-0.80, thumb_mcp=-0.35, thumb_pip=-0.60, index_abad=0.0, index_mcp=0.85,
                  index_pip=0.95, middle_abad=0.10, middle_mcp=0.0, middle_pip=0.0, ring_mcp=0.10, pinky_mcp=0.15), 1.2)]),
    hand("finger_wave", "Dynamic: fingers bend and extend one after another (index, middle, ring, pinky, thumb).",
         [kf(OPEN, 0.8, 0.2),
          kf(dict(index_mcp=1.2, index_pip=1.3), 0.6, 0.1),
          kf(dict(index_mcp=0.0, index_pip=0.0, middle_mcp=1.2, middle_pip=1.5), 0.6, 0.1),
          kf(dict(middle_mcp=0.0, middle_pip=0.0, ring_mcp=1.3), 0.6, 0.1),
          kf(dict(ring_mcp=0.0, pinky_mcp=1.3), 0.6, 0.1),
          kf(dict(pinky_mcp=0.0, thumb_mcp=-0.6, thumb_pip=-1.0), 0.6, 0.1),
          kf(OPEN, 0.8, 0.0)]),
]


def arm(name, desc, keyframes, hand_gesture=""):
    return {"name": name, "description": desc, "model": "g2_arm", "hands": ["right"], "convention": "right",
            "units": "rad", "source": "experimental", "status": "unverified_directions",
            "hand_gesture": hand_gesture, "keyframes": keyframes}


Z = {f"arm_joint{i}": 0.0 for i in range(1, 8)}
ROBOT = [
    arm("arm_neutral", "Neutral: all 7 right-arm joints at 0 (URDF zero configuration; check it is a safe hanging pose).",
        [kf(Z, 2.0)]),
    arm("arm_raise_hand", "Raise the right hand (shoulder lift, elbow bent). Directions unverified: check with the sliders.",
        [kf(m(Z, dict(arm_joint2=-1.2, arm_joint4=-1.2)), 2.5, 1.0)], "open"),
    dict(arm("arm_wave", "Wave hello: elbow out at shoulder height, forearm vertical, palm forward; the hand swings "
             "side to side three times (elbow joint4 + wrist joint7). Checked on the real G2 on 2026-12-16.",
             [kf(m(Z, dict(arm_joint1=-0.5, arm_joint2=-0.5, arm_joint3=2.0, arm_joint4=-1.96, arm_joint5=-2.02)), 2.5, 0.3)]
             + [kf(dict(arm_joint4=round(-1.96 + s * 0.3, 2), arm_joint7=s * 0.3), 0.7) for s in (1, -1, 1, -1, 1, -1)]
             + [kf(dict(arm_joint4=-1.96, arm_joint7=0.0), 0.5)], "open"), status="verified_on_robot"),
    arm("arm_handshake", "Extend the right arm forward for a handshake (simulated posture only). Directions unverified.",
        [kf(m(Z, dict(arm_joint2=-0.6, arm_joint4=-0.9)), 2.5, 1.5)], "relaxed"),
    arm("arm_point", "Point forward with the arm and the index finger. Directions unverified.",
        [kf(m(Z, dict(arm_joint2=-1.3, arm_joint4=-0.2)), 2.5, 1.5)], "pointing"),
]

for sub, items in (("hand", HAND), ("robot", ROBOT)):
    (D / sub).mkdir(parents=True, exist_ok=True)
    for g in items:
        (D / sub / f"{g['name']}.json").write_text(json.dumps(g, indent=1), encoding="utf-8")
print(f"wrote {len(HAND)} hand and {len(ROBOT)} robot gestures to {D}")
