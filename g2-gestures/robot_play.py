#!/usr/bin/env python3
"""Play a right-arm gesture (gestures/robot/<name>.json) on the REAL G2 through agibot_gdk, then return to the start pose.

Every step uses Robot.move_arm_joint: the robot's planner checks self-collision before it moves, and the call blocks
until the pose is reached. Contact collision detection (stop on unexpected force) is switched on before moving.
Only gestures with status "verified_on_robot" run, unless --allow-unverified is given. The fingers are not moved.

Run inside the g2dev container, with someone at the E-stop:
  source ~/.cache/agibot/app/env.sh
  LD_PRELOAD=/usr/lib/x86_64-linux-gnu/libexpat.so.1 python3 -u robot_play.py arm_wave
"""
import argparse
import json
import sys
import time
from pathlib import Path

R_JOINTS = ["idx6%d_arm_r_joint%d" % (i, i) for i in range(1, 8)]
GESTURES = Path(__file__).resolve().parent / "gestures" / "robot"


def poses(gesture, start):
    """Absolute 7-joint targets, one per keyframe; joints a keyframe leaves out keep their last value."""
    cur, out = list(start), []
    for k in gesture["keyframes"]:
        for name, val in k["joints"].items():
            cur[int(name.removeprefix("arm_joint")) - 1] = float(val)
        out.append((list(cur), float(k.get("hold_s", 0.0))))
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("gesture", help="name of a file in gestures/robot/, e.g. arm_wave")
    ap.add_argument("--allow-unverified", action="store_true", help="also run gestures never checked on the robot")
    ap.add_argument("--no-return", action="store_true", help="stay in the last pose")
    ap.add_argument("--sensitivity", type=int, default=2, choices=(1, 2, 3), help="contact collision sensitivity")
    a = ap.parse_args()

    gesture = json.loads((GESTURES / f"{a.gesture}.json").read_text(encoding="utf-8"))
    if gesture.get("status") != "verified_on_robot" and not a.allow_unverified:
        sys.exit(f"{a.gesture}: status is {gesture.get('status')!r}, not verified_on_robot (use --allow-unverified)")
    if gesture.get("hands") != ["right"]:
        sys.exit(f"{a.gesture}: only right-arm gestures are supported")

    import agibot_gdk as g
    g.gdk_init()
    r = g.Robot()
    time.sleep(2)
    try:
        cfg = g.CollisionDetectionConfig()
        cfg.is_enabled, cfg.sensitivity, cfg.checkout_timeout_ms = True, a.sensitivity, 500
        r.set_collision_detection_config(cfg)
        st = {s["name"]: s["motor_position"] for s in r.get_joint_states()["states"]}
        start = [st[n] for n in R_JOINTS]
        print("start:", [round(x, 3) for x in start])
        ok = True
        for i, (target, hold) in enumerate(poses(gesture, start), 1):
            try:
                r.move_arm_joint(target, [0.5] * 7, 1)
            except Exception as e:  # planner rejection (e.g. self-collision) or controller error: stop here
                print(f"keyframe {i}: REJECTED {e!r}")
                ok = False
                break
            print(f"keyframe {i}: ok")
            time.sleep(hold)
        if not a.no_return:
            r.move_arm_joint(start, [0.5] * 7, 1)
            print("returned to start")
        s = r.get_motion_control_status()
        print("collision pairs:", list(s.collision_pairs_1), list(s.collision_pairs_2), "error:", s.error_code, s.error_msg)
        return 0 if ok else 1
    finally:
        g.gdk_release()


if __name__ == "__main__":
    sys.exit(main())
