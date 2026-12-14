# Lab PC launch fixes — 2026-12-14

Work done on the lab PC (`Precision-5860-Tower`, checkout `~/Agibot-G2`).
Everything is committed on `main` locally but **not yet on GitHub**. See "How to push" at the end.

## Commands that now work

```bash
cd ~/Agibot-G2 && git pull --ff-only                                   # update from GitHub
cd ~/Agibot-G2 && bash g2-shirt-color/sim/demo_full.sh --no-llm        # YOLO without Llama
cd ~/Agibot-G2 && bash g2-shirt-color/sim/demo_full.sh                 # YOLO with Llama
cd ~/Agibot-G2 && bash g2-gestures/demo_gestures.sh --hand right       # gestures
cd ~/Agibot-G2 && bash g2-shirt-color/sim/demo_full.sh --scene extended --camera virtual --camera-mode manual --no-llm
```

## 1. The simulation would not launch

**Symptom:** `demo_full.sh` and `g2-gestures/demo_gestures.sh` failed with "file not found".

**Cause A: the scripts were not on `main`.** `demo_full.sh` and the whole `g2-gestures/` folder existed only on
`feature/isaac-sim-llama-integration`. The lab PC tracks `main`, so `git pull` never brought them in.
**Fix:** `main` fast-forwarded to the feature branch (17 commits, no conflicts).

**Cause B: the Docker container `geniesim3` was stopped** (state `exited`, probably since a reboot).
`geniesim docker5.1 up` refuses to start while a stopped container with that name exists, so `lab_start.sh`
aborted, and `demo_gestures.sh` only printed "container is not running".
**Fix (commit `ce5228d`):**
- `g2-shirt-color/sim/lab_start.sh`: if the container exists but is stopped, run `geniesim docker5.1 down`, then `up`.
- `g2-shirt-color/sim/lab_start.sh`: new option `--container-only` starts the container and runs no demo.
- `g2-gestures/demo_gestures.sh`: starts the container through `lab_start.sh --container-only` instead of failing.

**Checked:** both launchers pass `--check` inside the container. That covers Isaac Sim python, ROS 2 jazzy, the GPU
(RTX 6000 Ada), the `.venv-sim` environment, YOLO weights, the OmniHand URDF and 14 gestures.

## 2. No YOLO output with `--scene extended`

**Symptom:** the sim ran and the camera published at ~59 Hz, but `perception.jsonl` stayed empty and the annotated
view never updated.

**Cause:** the YOLO node (`ros2_node.py`) received the first camera frame and then no more. All threads sat
idle and nothing was logged (checked with `py-spy dump`). A second copy of the node started on the same running
scene worked (~30 results/s with 6 people). So this was not the scene: the subscription in that process stopped
delivering frames. This is an intermittent hang in the ROS 2 (rclpy) multi-threaded executor and can happen in any
scene.

**Fix (commit `fcd4f4a`):**
- `g2-shirt-color/ros2_node.py`: camera watchdog. If no frame arrives for `stall_resubscribe_s` seconds
  (default 5, `0` = off) after frames were flowing, the node logs
  `no camera frame for 5 s ... re-subscribing (#n)` and recreates the image subscription.
- `g2-shirt-color/g2_shirt_color/pipeline.py`: `device_info()` now reports the device the YOLO predictor really
  uses. `yolo.log` used to say `YOLO device: cpu` while YOLO actually ran on the GPU; it now says `cuda:0`.

**Checked:** real camera, 596 results in 20 s. Forced 8 s camera pause: the watchdog fired and results resumed.
Confirmed on the lab PC after restarting the demo.

## 3. Manual camera snapped back to 0°

**Symptom:** in `--camera-mode manual`, moving the camera with the mouse in the Isaac Sim window flickered and
jumped back to 0°.

**Cause:** `sim/spawn_people_publish.py` rewrote the head camera pose on every frame from its controller yaw/pitch,
which stays at 0° unless the dashboard / `camera_teleop.py` / ROS 2 `/g2sc/camera/cmd` changes it. A viewport drag
was overwritten on the next frame.

**Fix (commit `7d1df5e`):** in manual and static mode, a change of the virtual camera prim that the script did not
make is adopted as the new yaw/pitch:
- `sim.log` shows `camera moved in the viewport -> yaw .. pitch .. (kept)`.
- The camera stays on the robot head; only its direction is kept.
- Dashboard / teleop commands continue from that direction.
- Sweep and spin modes are unchanged.

**Checked:** headless test with an external `TransformPrimCommand` to yaw 40° / pitch 20°: the direction was kept
for 450+ frames. Confirmed on the lab PC with a real mouse drag after restarting the simulation.

Other ways to turn the camera: the dashboard (http://127.0.0.1:8080) or, inside the container,
`docker exec -it -w /workspace/g2sc geniesim3 python3 camera_teleop.py` (A/D turn, W/S tilt, R reset, 0–9 look at a person).

## Commits (local `main`, not yet on GitHub)

| Commit | What |
|---|---|
| `6833ba7` and 16 earlier | the feature branch `feature/isaac-sim-llama-integration` (fast-forward) |
| `ce5228d` | Lab launch: restart a stopped geniesim3 container; gestures demo starts the container itself |
| `fcd4f4a` | YOLO node: camera watchdog re-subscribes when frames stop; log the real YOLO device |
| `7d1df5e` | Sim: keep the head camera where it is dragged in the viewport (manual/static mode) |
| (this file) | Report: lab PC launch fixes |

## How to push

The lab PC has no saved GitHub login (and no git `user.name` / `user.email`; the commits above use the repo's
author `PasisHMM`). From the lab PC:

```bash
cd ~/Agibot-G2 && git push origin main
```

- **Username:** your GitHub username.
- **Password:** a personal access token, not your GitHub password. Create one at https://github.com/settings/tokens:
  - a classic token needs the `repo` scope;
  - a fine-grained token needs access to `Agibot-G2` with **Contents: Read and write**.
- Nothing shows while you paste the token; press Enter.

A token that was pasted into a chat should be deleted on GitHub and replaced with a new one.
