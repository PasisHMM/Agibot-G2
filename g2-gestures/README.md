# g2-gestures — OmniHand Pro 2025 / AGIBOT G2 gestures in Isaac Sim (simulation only)

Independent of `g2-shirt-color` (no YOLO, Llama, GDK or ROS 2). Tutorials:
[GESTURE_TUTORIAL.md](GESTURE_TUTORIAL.md) (standalone hand, standard G2) and
[ROBOT_OMNIHAND_TUTORIAL.md](ROBOT_OMNIHAND_TUTORIAL.md) (complete G2 with two OmniHand Pro 2025, `demo_robot_omnihand.sh`).

```text
demo_gestures.sh        one-command launcher (host -> Genie Sim container -> omni_python gesture_app.py)
demo_robot_omnihand.sh  G2 + two OmniHand Pro 2025 (assembly, arms, wrists, fingers); robot_omnihand_app.py
gesture_app.py          Isaac Sim 5.1 app: loads the hand / robot with physics, omni.ui window, UDP commands
gesture_cli.py          script interface (play, set, freeze, capture, keyframes, joint test)
inspect_joints.py       asset search and joint inspection (URDF, USD, PhysX runtime) -> JSON
gestures_core/          pure-Python logic: models, gesture files, validation, interpolation, controller, joint test
models/                 joint data from the official AgiBot descriptions (+ tools/ to rebuild them)
gestures/hand|robot     built-in gestures (experimental); gestures/custom = your saved gestures
tests/                  offline tests: python -m pytest  (run inside g2-gestures/)
```

## Real robot: `robot_play.py`

Plays a right-arm gesture from `gestures/robot/` on the real G2 (agibot_gdk, inside the `g2dev` container), then
returns the arm to where it started. Each keyframe is a planned `move_arm_joint` (the robot checks self-collision
first) and contact collision detection is switched on. Only gestures with status `verified_on_robot` run
(`--allow-unverified` for the others). Fingers are not moved. Keep someone at the E-stop.

```bash
source ~/.cache/agibot/app/env.sh
LD_PRELOAD=/usr/lib/x86_64-linux-gnu/libexpat.so.1 python3 -u robot_play.py arm_wave
```

`arm_wave` (verified 2026-12-16): elbow out at shoulder height, forearm vertical, palm forward, hand swings side to side.
