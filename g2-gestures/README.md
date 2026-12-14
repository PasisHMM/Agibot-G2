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
