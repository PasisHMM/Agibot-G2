# Laptop setup (phase 1: Windows, native)

Tested on: Windows 11, RTX 4060 Laptop GPU (8 GB, driver 617.42), Python 3.12.15, torch 2.14.0+cu130,
ultralytics 8.4.145, opencv-python 5.0.0.93, numpy 2.5.3.
Phase 2 (ROS 2 Jazzy node) is in the second half of this file.

## 1. Python 3.12 environment

Python 3.10-3.12 is required (3.13+ is not supported by the pinned versions). The easiest way is
[uv](https://docs.astral.sh/uv/), which downloads a matching Python by itself:

```powershell
cd "D:\unic\Semester 6\Smart Factory\Agibot G2\g2-shirt-color"
uv venv .venv --python 3.12
```

Without uv: install Python 3.12 (`py install 3.12`), then `py -3.12 -m venv .venv`.

## 2. Packages

```powershell
uv pip install --python .venv\Scripts\python.exe torch==2.14.0 torchvision==0.29.0 --index-url https://download.pytorch.org/whl/cu130
uv pip install --python .venv\Scripts\python.exe -r requirements.txt
```

(With plain pip: `.venv\Scripts\python.exe -m pip install ...` with the same arguments.)
No NVIDIA GPU: install torch without `--index-url` (CPU build); everything still works, slower.

Check:

```powershell
.venv\Scripts\python.exe -c "import torch, ultralytics; print(torch.__version__, torch.cuda.is_available(), ultralytics.__version__)"
```

Expected: `2.14.0+cu130 True 8.4.145`.

## 3. Models (once, needs internet)

```powershell
.venv\Scripts\python.exe scripts\download_models.py --all
```

Expected:

```
OK   yolov8n-pose.pt  sha256=c6fa93dd1ee4a2c1...
OK   yolov8s-pose.pt  sha256=234314cd8baf6261...
```

## 4. Tests

```powershell
.venv\Scripts\python.exe -m pytest -q
```

Expected: `54 passed`. The model smoke test is skipped if the model file is missing.

## 5. Images

```powershell
.venv\Scripts\python.exe run_images.py path\to\photos --out outputs\images --name Anna
```

Writes `*_annotated.jpg`, `results.json` and `results.csv` to `outputs\images`. Options:
`--imgsz 320|480|640`, `--model models/yolov8s-pose.pt`, `--config my.yaml`.

## 6. Webcam

```powershell
.venv\Scripts\python.exe run_webcam.py
```

- The window shows boxes, keypoints, the torso polygon (yellow), color label + swatch, FPS and
  per-stage timings. Green box = the person the robot would talk to.
- Type a sentence in the **terminal** and press Enter, e.g. `Hi Genie, my name is Anna`. The name is
  parsed, 5 frames are analyzed, and the answer is printed and shown as `ROBOT: ...`.
- Window keys: `q` quit, `t` trigger without a name, `s` save raw + annotated frame to `outputs\webcam`.
- Options: `--camera 1`, `--imgsz 320`, `--every 3` (process every 3rd frame), `--width/--height`.

## 7. Accuracy test

Put the photos in `data\eval\` (git-ignored) with `data\eval\labels.csv`:

```csv
filename,upper_color,lighting,notes
img01.jpg,dark blue,lab,hoodie
img02.jpg,white,daylight,
```

`upper_color` = one of black, gray, white, red, orange, yellow, green, cyan, blue, purple, pink,
brown, beige (optional `dark`/`light` prefix) or `pattern`; the label is for the person closest to
the camera. `lighting` = lab / daylight / indoor.

```powershell
.venv\Scripts\python.exe eval_accuracy.py --data data\eval --out outputs\eval
```

Writes `outputs\eval\eval_report.md` (accuracy, per-color errors, per-lighting, timings).

## Troubleshooting

| Problem | Fix |
|---|---|
| `Model file not found` | Run `scripts\download_models.py`. |
| `torch.cuda.is_available()` is False | Reinstall torch from the cu130 index; update the NVIDIA driver (CUDA 13 needs driver >= 580). |
| `cannot open camera 0` | Close other apps using the camera (Teams, Zoom); try `--camera 1`. |
| Webcam only ~10 FPS while pipeline time is ~30 ms | The camera itself delivers ~10 FPS at 1280x720 in low light; more light or `--width 640 --height 480` helps. |
| Ultralytics tries to download / install something | Should not happen: the package sets `YOLO_OFFLINE=1`. Make sure `lap` is installed (it is in `requirements.txt`). |

---

# Phase 2: ROS 2 Jazzy node (Docker)

The laptop's WSL distro is **Ubuntu 26.04**, and ROS 2 Jazzy has packages only for Ubuntu 24.04. So
ROS 2 runs in **our own Docker image** `g2sc-ros:jazzy` (based on the official `ros:jazzy-ros-base`).
The same image can run next to the Genie Sim container on the lab VM in phase 3. AgiBot's images are
not changed.

Needs Docker Desktop (WSL2 backend) running. The repository folder is mounted into the container, so
code changes need no rebuild. Only a change to `requirements.txt` or the Dockerfile needs a rebuild.

## 1. Build the image (once, about 3.6 GB, CPU PyTorch)

PowerShell, in `g2-shirt-color`:

```powershell
docker build -f docker/Dockerfile.ros -t g2sc-ros:jazzy .
```

For CUDA inside the container, add `--build-arg TORCH_INDEX=https://download.pytorch.org/whl/cu130`
and run the container with `--gpus all`. This has not been tested yet; CPU is fast enough here.

## 2. Automatic end-to-end test

```powershell
docker run --rm -v "${PWD}:/ws/g2-shirt-color" g2sc-ros:jazzy bash docker/ros_demo.sh outputs/samples continuous
```

The script starts `replay_publisher.py`, which publishes the images in `outputs/samples` at 10 Hz,
letterboxed to 640x400 like the G2 head camera, plus a fake 2 m depth image. It then starts
`ros2_node.py`, sends a voice-like utterance and calls the trigger service.
Expected output (shortened):

```
--- topic rates (5 s)
average rate: 8.2
--- voice trigger via /shirt_color/utterance
data: Hello Anna, nice to meet you! You have a nice black shirt.
--- service trigger /shirt_color/trigger
std_srvs.srv.Trigger_Response(success=True, message='Hello! You have a nice black shirt.')
```

Annotated frames, JSON and logs are written to `outputs/ros_demo/`. Use `on_demand` instead of
`continuous` to test the trigger-only mode.

Put your own photos in a folder (for example `outputs/myphotos`) and pass that folder instead. For a
video, record one (for example with the Windows Camera app), copy it into the repo folder, and replay it:
`python3 replay_publisher.py --source outputs/clip.mp4 --size 640x400`.

## 3. Manual use and viewing the annotated image

Start the container **from the WSL Ubuntu shell**, so that GUI windows appear through WSLg:

```bash
cd "/mnt/d/unic/Semester 6/Smart Factory/Agibot G2/g2-shirt-color"
docker run -it --rm --name g2sc -e DISPLAY=:0 -v /tmp/.X11-unix:/tmp/.X11-unix \
    -v "$PWD:/ws/g2-shirt-color" g2sc-ros:jazzy bash
```

Inside the container, run each command in its own terminal. Open more terminals with
`docker exec -it g2sc bash`, then `source /opt/ros/jazzy/setup.bash` in each.

```bash
python3 replay_publisher.py --source outputs/samples --size 640x400
python3 ros2_node.py --ros-args -p image_topic:=/genie_sim/head_front_camera_rgb -p mode:=continuous
ros2 run rqt_image_view rqt_image_view /shirt_color/annotated
ros2 topic echo /shirt_color/sentence
ros2 topic pub --once /shirt_color/utterance std_msgs/msg/String "{data: 'my name is Anna'}"
ros2 service call /shirt_color/trigger std_srvs/srv/Trigger
```

`rqt_image_view` starts without errors through WSLg. Whether its window actually appears has not
been checked yet.

## Node reference (`ros2_node.py`)

| Parameter | Default | Meaning |
|---|---|---|
| `image_topic` | `/genie_sim/head_front_camera_rgb` | `sensor_msgs/Image` input (rgb8, bgr8, rgba8, bgra8, mono8) |
| `depth_topic` | `""` (off) | optional depth (16UC1 mm or 32FC1 m); people beyond `depth.max_distance_m` are ignored |
| `mode` | `continuous` | `continuous` (every k-th frame, tracking + smoothing) or `on_demand` (only triggers) |
| `every_k` | `1` | process every k-th frame in continuous mode |
| `imgsz` / `model` / `config` | from YAML | overrides |
| `burst_frames` | `5` (YAML) | frames analyzed per trigger |
| `utterance_requires_name` | `true` | ignore utterances without "my name is ..." / "I'm ..." |
| `publish_annotated` | `true` | publish `/shirt_color/annotated` |
| `save_dir` / `save_every` | `""` / `0` | save annotated trigger frames (+ JSON), and every N-th continuous frame |
| `trigger_timeout_s` | `5.0` | service waits this long for frames |

| Topic / service | Type | Content |
|---|---|---|
| `/shirt_color/utterance` (in) | `std_msgs/String` | recognized speech, e.g. `Hi Genie, my name is Anna` |
| `/shirt_color/trigger` (service) | `std_srvs/Trigger` | burst analysis, `message` = sentence |
| `/shirt_color/result` (out) | `std_msgs/String` | JSON: persons (box, conf, keypoint conf, color, share, second color, mean RGB, distance, status/reason), target, sentence, timings, `trigger`, stamp |
| `/shirt_color/sentence` (out) | `std_msgs/String` | sentence after each trigger |
| `/shirt_color/annotated` (out) | `sensor_msgs/Image` bgr8 | overlay image |

## Troubleshooting (phase 2)

| Problem | Fix |
|---|---|
| `docker: error during connect` | Start Docker Desktop. |
| `bash\r: No such file` | The `.sh` file has CRLF endings. `.gitattributes` forces LF; run `git add --renormalize .` |
| Service returns `no camera frames within 5.0 s` | Wrong `image_topic` or no publisher. Check with `ros2 topic list` and `ros2 topic hz <topic>`. |
| No `/shirt_color/result` in on_demand mode | Expected: results come only after an utterance or trigger. |
| Two containers do not see each other's topics | Use one container, or start both with `--network host` (Linux) and the same `ROS_DOMAIN_ID`. |
