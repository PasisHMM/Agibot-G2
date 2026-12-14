# g2-gestures — OmniHand Pro 2025 / AGIBOT G2 gestures in Isaac Sim (simulation only)

Independent of `g2-shirt-color` (no YOLO, Llama, GDK or ROS 2). Tutorial: [GESTURE_TUTORIAL.md](GESTURE_TUTORIAL.md).

```text
demo_gestures.sh        one-command launcher (host -> Genie Sim container -> omni_python gesture_app.py)
gesture_app.py          Isaac Sim 5.1 app: loads the hand / robot with physics, omni.ui window, UDP commands
gesture_cli.py          script interface (play, set, freeze, capture, keyframes, joint test)
inspect_joints.py       asset search and joint inspection (URDF, USD, PhysX runtime) -> JSON
gestures_core/          pure-Python logic: models, gesture files, validation, interpolation, controller, joint test
models/                 joint data from the official AgiBot descriptions (+ tools/ to rebuild them)
gestures/hand|robot     built-in gestures (experimental); gestures/custom = your saved gestures
tests/                  offline tests: python -m pytest  (run inside g2-gestures/)
```
