# Real robot (AgiBot G2): deploy and run

Goal: G2 Shirt Color runs **on the robot**, without a connected PC, reachable over Wi-Fi in a browser.
It must not break the grasp demo.

Status: every script was dry-run on a PC inside a Linux container with a **fake** `agibot_gdk`
(`tests/fake_gdk/`, `tests/robot_sim_test.sh`). **None of it has run on the real G2 yet.**
Do the steps in order and stop at the first failure. Each step lists what to expect.

## What is known about the robot (from the grasp demo and the G2 docs)

- SSH: `ssh agi@10.42.1.101` with the PC on a static `10.42.1.102/24` (wired or developer network).
  The password is in the AgiBot docs.
- The grasp demo runs YOLO **on the robot**. Its venv has aarch64 wheels: `torch==2.14.0` (CUDA 13),
  `ultralytics==8.4.145`, `opencv-python==5.0.0.93`, `numpy==2.5.3`. Its setup screen expects "thor",
  which strongly suggests an **NVIDIA Jetson Thor** board (Premium). Step 2 confirms the board.
- Camera: `agibot_gdk.Camera().get_latest_image(CameraType.kHeadColor, 500.0)` returns JPEG,
  640x400. Depth (`kHeadDepth`) is uint16 mm and is not time-synced with color.
- Voice: `agibot_gdk.Interaction()` with `set_language`, `play_tts`, `set_call_mode`, `get_asr_text`,
  `get_func_status`. Their exact runtime behavior is **not documented**.
- The robot has **never spoken** in our previous tries. Step 3 tests that first.

## Step 1: Build the bundle on the PC

In PowerShell, in `g2-shirt-color`:

```powershell
.venv\Scripts\python.exe scripts\download_models.py --all
bash robot/make_wheelhouse.sh 3.12      # Git Bash or WSL; needs pip or uvx
.venv\Scripts\python.exe robot\make_bundle.py
scp outputs\g2-shirt-color-robot.tar.gz agi@10.42.1.101:~/
```

- `make_wheelhouse.sh` needs internet and Git Bash. It is only needed for install variant B.
  Use the Python version that step 2 reports.
- `make_bundle.py` prints the archive path and size. Expect about 30 MB.

## Step 2: Read-only check on the robot

```bash
ssh agi@10.42.1.101
tar xzf g2-shirt-color-robot.tar.gz && cd g2-shirt-color
source ~/app/env.sh && source ~/app/gdk/scripts/env.sh
python3 robot/check_robot.py --grasp-venv ~/G2-robot-grasp-demo/.venv
```

Set `--grasp-venv` to the actual path of the grasp demo's `.venv`. Without the option the script
searches `~/*grasp*/.venv`.

The script writes `robot/robot_check.md` and `robot_check.json` and saves `head_color_test.jpg`.
Copy them back to the PC:

```powershell
scp agi@10.42.1.101:~/g2-shirt-color/robot/robot_check.* .
```

Check these fields:

| Field | Meaning |
|---|---|
| `board.guess` | "NVIDIA Jetson Thor" means Premium (CUDA path). "unknown / possibly Huixi R1" means Basic (CPU/ONNX path) |
| `system.os`, `system_python.python` | OS and Python version. The Python version selects the wheelhouse |
| `venv …: torch / cuda_available / ultralytics / lap` | Whether the grasp demo venv can run our code (variant A) |
| `system.home_free_gb`, `ram_available` | Need about 0.5 GB disk for variant A, 4–6 GB for variant B |
| `gdk.kHeadColor` | width, height, encoding, `jpeg: True`, `get_ms` |
| `gdk.interaction_methods / interaction_doc` | Real signatures of `get_asr_text`, `register_callback`, ... Paste them into the report |
| `system.port_5001_in_use` | Must be 0 |

## Step 3: Speech test (makes sound, changes volume to 70)

```bash
python3 robot/check_robot.py --speech --grasp-venv ~/G2-robot-grasp-demo/.venv
```

Listen for "Hello! This is the shirt color speech test." Write down yes or no in the report together
with `gdk.speech_test` and `func_status_after`.

If there is no sound:

1. Check System Settings, "Intelligent Conversation" and volume on the robot tablet.
2. Check whether the robot needs internet for TTS. `system.internet` shows "yes" or "no".
3. Run the robot app with `TTS=print` (text only on the browser page and in the log). This was the
   agreed fallback.

## Step 4: Install (offline, no sudo)

**Variant A (recommended first): reuse the grasp demo venv read-only. Installs nothing.**

```bash
bash robot/install.sh --use-grasp-venv ~/G2-robot-grasp-demo/.venv --service
```

**Variant B: own venv, from the grasp demo's wheelhouse plus `robot/wheelhouse`.**

```bash
bash robot/install.sh --own-venv ~/G2-robot-grasp-demo/wheelhouse --service
```

Expected output (as in the container dry run; numbers will differ):

```
using /home/agi/G2-robot-grasp-demo/.venv/bin/python3
self-test: device=cuda (...), imgsz=640, empty frame median 1x.x ms
self-test: bus.jpg -> 3 persons, sentence: Hello! You have a nice beige shirt.
timings ms (median): yolo .., torso .., color .., total ..
self-test ok
service installed. Start:  systemctl --user start g2-shirt-color
```

What the installer does and does not touch:

- It **does not modify** the grasp demo folder, its venv, `~/app` or any system settings.
- It writes only inside `~/g2-shirt-color` and `~/.config/systemd/user/g2-shirt-color.service`.
- Variant A: if the grasp venv has no `lap`, tracking is switched off automatically. Continuous mode
  then has no per-person smoothing; triggers still vote over 5 frames.

## Step 5: Run

Settings are in `robot/robot.env`:

| Setting | Default |
|---|---|
| `MODE` | `continuous` |
| `EVERY` | `3` |
| `TTS` | `gdk` (`print` = text only) |
| `ASR` | `gdk` (`none` = only browser and terminal triggers) |
| `IMGSZ` | `640` |
| `MODEL` | `models/yolov8n-pose.pt` |
| `PORT` | `5001` |
| `VOLUME` | `70` |

Manual start, to see the output:

```bash
bash robot/run_robot.sh
```

As a service, with no SSH session needed afterwards:

```bash
systemctl --user start g2-shirt-color
systemctl --user status g2-shirt-color
tail -f outputs/robot/service.log
systemctl --user stop g2-shirt-color
```

Optional autostart at boot: `systemctl --user enable g2-shirt-color && loginctl enable-linger agi`.
`enable-linger` may need permission; if it is refused, start the service by hand.

**Browser page:** open `http://<robot-wifi-ip>:5001` from any device on the same Wi-Fi.

- It shows a live annotated stream, the last sentence and the JSON.
- It has a text box ("my name is Anna") and a Trigger button.
- `hostname -I` on the robot shows its IPs.

**Voice:** say "Hi Genie" if the wake word is needed, then "Hello, my name is Anna".

- The app polls `get_asr_text()` (call mode is on with `ASR=gdk`).
- On a name, it analyzes 5 frames and speaks the sentence.
- Utterances without a name are logged and ignored. Use `--any-utterance` in `EXTRA_ARGS` to react to every utterance.

**Outputs:** `outputs/robot/results.jsonl` (one JSON line per answer) and `*_trigger.jpg` (annotated frame).

**Grasp demo:** do **not** run it at the same time. Both use the head camera and the GDK, and its web
panel uses port 5000. Stop our service first (`systemctl --user stop g2-shirt-color`).

## Step 6: Speed options

| Board | Path |
|---|---|
| Jetson (CUDA) | PyTorch on CUDA works as installed. For more speed, run `bash robot/export_model.sh engine` (TensorRT FP16, needs the `tensorrt` module, which `check_robot.py` reports) and set `MODEL=models/yolov8n-pose.engine`. |
| Huixi R1 / CPU | Start with `IMGSZ=320` or `480`, `MODE=on_demand`, `EVERY=5`, and measure with `selftest.py`. For ONNX: put an `onnxruntime` aarch64 wheel in `robot/wheelhouse` (see `make_wheelhouse.sh`), install it, run `bash robot/export_model.sh onnx` and set `MODEL=models/yolov8n-pose.onnx`. |
| Huixi R1 NPU | Not done. It would need the vendor's model compiler (convert ONNX to the NPU format, INT8 calibration with sample images) and the vendor runtime on the robot. YOLO-pose post-processing (keypoints, NMS) usually stays on the CPU. Ask AgiBot for the Huixi toolchain. |

Timing measured in the dry run (x86 laptop CPU in Docker, so only a rough reference):
YOLO 24.5 ms + torso 0.2 + color 1.5 = 26 ms per frame at 640.

## Troubleshooting

| Problem | Fix |
|---|---|
| `ModuleNotFoundError: agibot_gdk` | Source `~/app/env.sh` and `~/app/gdk/scripts/env.sh`. `run_robot.sh` does it; check that the paths exist. |
| `gdk_init failed` | Robot in the wrong mode, or another process holds the GDK. Stop the grasp demo, check `mode_switch` (grasp demo README). |
| Black or no image on the page | `check_robot.py`: does `kHeadColor` deliver `jpeg: True`? Try `--no-depth` in `EXTRA_ARGS`. |
| Robot does not speak | Step 3. Use `TTS=print` as the fallback. |
| ASR never triggers | `ASR=gdk` turns on call mode, and `get_asr_text` may behave differently from what we assume. Check `interaction_doc` in robot_check.md and the log lines `[asr] ...`. Meanwhile use the browser text box. |
| Port 5001 busy | Set `PORT=5002` in `robot/robot.env`. |
| Slow (> 2 s per answer) | Step 6. Use `IMGSZ=320` and on-demand mode. |
| Service does not start | `journalctl --user -u g2-shirt-color -n 50` and `outputs/robot/service.log`. |
