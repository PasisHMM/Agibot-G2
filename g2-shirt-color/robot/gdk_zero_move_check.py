#!/usr/bin/env python3
"""Check that the robot ACCEPTS arm commands from this PC, without moving it.

Sends ONE planned move_arm_joint for the right arm to its CURRENT position (target = start, so nothing moves even
when it is accepted). Before every arm move the GDK fetches mc_impl_config.json from the robot; when the robot's
GDK service does not answer (wrong mode, or robot GDK newer than this PC's) this fails after 1 s with
"Failed to get configmc_impl_config.json: response timeout".

Result: "move to current -> 0" = OK (motion commands work); "FAILED ..." = see robot/lab_wave.sh for the fixes.
Used on 2026-12-18 (lab report 2026-12-18-lab-packman-dialogue.md, 4.3).

Run inside g2dev:  source ~/.cache/agibot/app/env.sh && python3 -u robot/gdk_zero_move_check.py
"""
import time

import agibot_gdk as g

R = ["idx6%d_arm_r_joint%d" % (i, i) for i in range(1, 8)]

g.gdk_init()
r = g.Robot()
time.sleep(2)
try:
    st = {s["name"]: s["motor_position"] for s in r.get_joint_states()["states"]}
    cur = [st[n] for n in R]
    print("current", [round(x, 3) for x in cur], flush=True)
    s = r.get_motion_control_status()
    print("control_mode", s.control_mode, "mode", s.mode, "error", s.error_code, repr(s.error_msg), flush=True)
    t = time.time()
    try:
        print("move to current ->", r.move_arm_joint(cur, [0.1] * 7, 1), flush=True)
    except Exception as e:
        print("move to current FAILED after %.1fs: %r" % (time.time() - t, e), flush=True)
finally:
    g.gdk_release()
