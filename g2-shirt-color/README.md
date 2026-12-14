# G2 Shirt Color

The AgiBot G2 sees a person and reports the color of their upper-body clothing
(the outer layer on the torso), for example:

```json
{"person": 1, "upper_color": "dark blue", "share": 0.71, "second_color": "white", "mean_rgb": [28, 40, 92]}
```

and turns it into a sentence such as *"Hello Anna, nice to meet you! You have a nice dark blue shirt."*

SF09 "Unboxing Humanoid Robot", Smart Factory, OTH Amberg-Weiden.

**Isaac Sim + YOLO + local Llama demo** (scenes, camera control, perception schema, Llama bridge, dashboard,
one-command start `sim/demo_full.sh`): see [docs/ISAAC_SIM_LLAMA_LAB_TUTORIAL.md](docs/ISAAC_SIM_LLAMA_LAB_TUTORIAL.md).
Camera types and controls: [docs/ISAAC_SIM_CAMERA_TUTORIAL.md](docs/ISAAC_SIM_CAMERA_TUTORIAL.md).

## How it works ("YOLO + our module")

1. **Person + keypoints**: Ultralytics YOLO-pose (`yolov8n-pose.pt`, optional `yolov8s-pose.pt`).
2. **Torso region (ours)**: shoulders (5, 6) and hips (11, 12) -> quadrilateral, shrunk 18 % from the
   sides, 12 % from the top (collar), 8 % from the bottom. Hips missing -> torso height = 1.4 x shoulder
   width, limited by the person box. Shoulders missing -> person skipped with a reason.
3. **Color (ours)**: gray-world white balance (gains from background pixels), HSV per pixel ->
   13 names (black, gray, white, red, orange, yellow, green, cyan, blue, purple, pink, brown, beige),
   "dark"/"light" prefix from the median brightness, dominant share, second color, mean RGB.
   Below 35 % -> "multicolor / pattern"; below 50 % or few pixels -> "not sure" wording.
4. **Target + sentence**: closest person facing the camera (else closest); burst voting on a trigger,
   per-track majority vote in continuous mode.

All thresholds are in [configs/default.yaml](configs/default.yaml).

## Layout

| Path | What |
|---|---|
| `g2_shirt_color/` | Core package, camera independent (no ROS / Isaac / robot imports). `ShirtColorYOLO(cfg)(frame_bgr, depth=None, name=None)` |
| `run_images.py` | Image folder -> annotated images + `results.json` + `results.csv` |
| `run_webcam.py` | Live webcam with overlay, FPS, stage timings and a typed "my name is X" trigger |
| `eval_accuracy.py` | Accuracy test on labeled photos (`data/eval/labels.csv`) |
| `scripts/download_models.py` | One-time model download with pinned SHA-256 |
| `tests/` | pytest: torso geometry, color logic (synthetic images), selection, smoothing, sentences, model smoke test |
| `ros2_node.py`, `replay_publisher.py`, `ros_image.py`, `docker/` | ROS 2 Jazzy node (adapter c), image replay, Image<->NumPy without cv_bridge, Docker image + end-to-end demo script |
| `sim/` | Isaac Sim scene (G2 + people with colored shirts + head camera -> ROS 2 / PNG) and lab-computer run scripts |
| `g2_app.py`, `g2_adapter.py`, `webview.py`, `robot/` | Standalone robot app (adapter d: G2 camera + voice via `agibot_gdk`, browser page on :5001), robot check, offline install, systemd user service |
| `docs/` | `SETUP_LAPTOP.md`, `ISAAC_SIM.md`, `ROBOT_DEPLOY.md`, `LINKSOUL.md`, reports in `docs/reports/` |

## Quick start (laptop)

See [docs/SETUP_LAPTOP.md](docs/SETUP_LAPTOP.md). Short version (Windows PowerShell):

```powershell
uv venv .venv --python 3.12
uv pip install --python .venv\Scripts\python.exe torch==2.14.0 torchvision==0.29.0 --index-url https://download.pytorch.org/whl/cu130
uv pip install --python .venv\Scripts\python.exe -r requirements.txt
.venv\Scripts\python.exe scripts\download_models.py --all
.venv\Scripts\python.exe -m pytest -q
.venv\Scripts\python.exe run_webcam.py
```

## Offline at runtime

Models load only from `models/`. Importing `g2_shirt_color` sets `YOLO_OFFLINE=1` and
`YOLO_AUTOINSTALL=false`, so Ultralytics never installs packages or downloads files at runtime
(set `G2SC_ALLOW_ONLINE=1` to turn this off).

## Licensing

Ultralytics YOLO and the YOLOv8 weights are licensed under **AGPL-3.0**. Code that uses them and is
distributed or offered as a network service must be released under AGPL-3.0 as well (or an
Ultralytics Enterprise license is needed). This project uses them, so it has to be released under AGPL-3.0 too;
the LICENSE file (full AGPL-3.0 text) still has to be added before the repository is shared further.
Photos of real people used for evaluation are not part of this repository.
