#!/usr/bin/env python3
"""Keyboard control of the SIMULATED G2 head camera, from a separate terminal (no Isaac Sim key conflicts).

    python3 camera_teleop.py                  # interactive keys
    python3 camera_teleop.py left 20          # one command, prints the camera state
    python3 camera_teleop.py look 2           # turn to person 2 (index from the scene)

Keys:  A / Left = turn left    D / Right = turn right    W / Up = tilt up    S / Down = tilt down
       R = reset    Space = pause/resume sweep/spin    M = manual   G = sweep   O = spin   T = static
       0-9 = look at person N    + / - = faster / slower    Q = quit
Talks UDP to 127.0.0.1:47110 (sim/spawn_people_publish.py --control-port). Standard library only.
Moves only the simulated camera / simulated robot model, never a real robot.
"""
from __future__ import annotations

import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "sim"))
from camctl import DEFAULT_PORT, send_command  # noqa: E402

KEYMAP = {"a": "left", "d": "right", "w": "up", "s": "down", "r": "reset", " ": "toggle",
          "m": "manual", "g": "sweep", "o": "spin", "t": "static",
          "\x1b[D": "left", "\x1b[C": "right", "\x1b[A": "up", "\x1b[B": "down"}


def show(st: dict) -> None:
    if "error" in st:
        print(f"\r! {st['error']}" + " " * 10)
        return
    print(f"\rmode {st.get('mode'):7s} yaw {st.get('yaw_deg', 0):6.1f}  pitch {st.get('pitch_down_deg', 0):5.1f} "
          f"{'PAUSED ' if st.get('paused') else ''}step {st.get('step_deg')}  speed {st.get('turn_speed')}   ",
          end="", flush=True)


def read_key() -> str:
    if os.name == "nt":
        import msvcrt
        c = msvcrt.getwch()
        if c in ("\x00", "\xe0"):
            return {"K": "\x1b[D", "M": "\x1b[C", "H": "\x1b[A", "P": "\x1b[B"}.get(msvcrt.getwch(), "")
        return c
    import termios
    import tty
    fd = sys.stdin.fileno()
    old = termios.tcgetattr(fd)
    try:
        tty.setraw(fd)
        c = sys.stdin.read(1)
        if c == "\x1b":
            c += sys.stdin.read(2)
        return c
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, old)


def main() -> int:
    port = int(os.environ.get("G2SC_CAMERA_PORT", DEFAULT_PORT))
    if len(sys.argv) > 1:
        st = send_command(" ".join(sys.argv[1:]), port)
        print(json.dumps(st, indent=1))
        return 0 if st.get("ok", "error" not in st) else 1
    print(__doc__.split("Talks UDP")[0])
    show(send_command("state", port))
    speed = None
    while True:
        k = read_key()
        if k.lower() == "q" or k == "\x03":
            print()
            return 0
        if k in "+-" and k:
            st = send_command("state", port)
            speed = max(5.0, (st.get("turn_speed") or 30.0) * (1.25 if k == "+" else 0.8))
            show(send_command(f"speed {speed:.1f}", port))
            continue
        if k.isdigit():
            show(send_command(f"look {k}", port))
            continue
        cmd = KEYMAP.get(k.lower() if len(k) == 1 else k)
        if cmd:
            show(send_command(cmd, port))


if __name__ == "__main__":
    sys.exit(main())
