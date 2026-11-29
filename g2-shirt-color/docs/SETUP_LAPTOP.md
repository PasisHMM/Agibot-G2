# Laptop setup (phase 1: Windows, native)

Tested on: Windows 11, RTX 4060 Laptop GPU (8 GB, driver 617.42), Python 3.12.15, torch 2.14.0+cu130,
ultralytics 8.4.145, opencv-python 5.0.0.93, numpy 2.5.3.
Phase 2 (ROS 2 Jazzy in WSL2) will be added to this file.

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

Expected: `47 passed`. The model smoke test is skipped if the model file is missing.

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
