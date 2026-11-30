# Laptop tutorial: run the shirt color detection on your own computer

This guide runs the "YOLO + our module" color detection on a **Windows laptop**. You need no robot,
no Isaac Sim and no ROS. You will:

1. analyze photos,
2. use the live webcam,
3. talk to it like to the robot ("my name is Anna"),
4. open the same browser page the robot will have,
5. measure accuracy on your own labeled photos.

Do the parts in order. Every part ends with a **checkpoint**. Parts 0–4 take about 15 minutes; most of
that is the one-time download (about 3 GB).

All commands are for **Windows PowerShell**. Open it in the project folder:

- Explorer: open `g2-shirt-color`, click the address bar, type `powershell`, press Enter.
- Or run: `cd "D:\unic\Semester 6\Smart Factory\Agibot G2\g2-shirt-color"`

> Already set up from before? If `.venv` exists in `g2-shirt-color` and Part 2's check prints
> `True 8.4.145`, skip to Part 3.

---

## Part 0: What you need

| | Required | Check |
|---|---|---|
| Windows 10/11 | yes | – |
| Internet | only for the setup (Parts 1–3) | – |
| [uv](https://docs.astral.sh/uv/) (installs Python 3.12 for you) | recommended | `uv --version` |
| NVIDIA GPU + driver | optional (CPU works, just slower) | `nvidia-smi` |
| Webcam | for Parts 5–6 | – |
| Git | only if you clone the code | `git --version` |

No uv yet? Install it once and open a new PowerShell window:

```powershell
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
```

## Part 1: Get the code

If you don't have the folder yet:

```powershell
git clone https://github.com/PasisHMM/Agibot-G2.git
cd Agibot-G2\g2-shirt-color
```

(Or download the ZIP from GitHub → "Code" → "Download ZIP", unpack it, and open `g2-shirt-color`.)

✅ **Checkpoint:** `dir` shows `run_webcam.py`, `run_images.py`, `g2_app.py`, `configs`, `g2_shirt_color`.

## Part 2: Python environment (one time)

```powershell
uv venv .venv --python 3.12
uv pip install --python .venv\Scripts\python.exe torch==2.14.0 torchvision==0.29.0 --index-url https://download.pytorch.org/whl/cu130
uv pip install --python .venv\Scripts\python.exe -r requirements.txt
```

No NVIDIA GPU? In the second line, leave out `--index-url ...`. That installs the CPU version.

Check:

```powershell
.venv\Scripts\python.exe -c "import torch, ultralytics; print(torch.cuda.is_available(), ultralytics.__version__)"
```

✅ **Checkpoint:**

- With an NVIDIA GPU: `True 8.4.145`.
- With CPU only: `False 8.4.145`.

## Part 3: Download the YOLO models (one time)

```powershell
.venv\Scripts\python.exe scripts\download_models.py --all
```

✅ **Checkpoint:**

```
OK   yolov8n-pose.pt  sha256=c6fa93dd1ee4a2c1...
OK   yolov8s-pose.pt  sha256=234314cd8baf6261...
```

From now on everything runs **offline**. The models load from the `models\` folder, and the program
never downloads anything by itself.

## Part 4: Self-test

```powershell
.venv\Scripts\python.exe -m pytest -q
```

✅ **Checkpoint:** `54 passed`. These tests check the torso geometry, the color naming (solid colors,
stripes, black/white/gray, dark and warm light), the person selection, the sentences, and one real
image.

## Part 5: Analyze photos

Put a few photos of people into a folder, for example `outputs\myphotos`. JPG and PNG both work. Then run:

```powershell
.venv\Scripts\python.exe run_images.py outputs\myphotos --out outputs\myphotos_result --name Anna
explorer outputs\myphotos_result
```

Output per photo:

```
img01.jpg: 1 person(s), 12 ms  ->  Hello Anna, nice to meet you! You have a nice dark blue shirt.
```

The result folder contains:

- `*_annotated.jpg`: each person with a box (green box = the person the robot would talk to),
  keypoints, the **yellow torso area** that is measured, and the color label with a color swatch.
- `results.json` / `results.csv`: every person with color, share, second color, mean RGB and timings.

No photos at hand? Two sample images come with Ultralytics:

```powershell
New-Item -ItemType Directory -Force outputs\samples | Out-Null
$assets = .venv\Scripts\python.exe -c "import ultralytics,pathlib;print(pathlib.Path(ultralytics.__file__).parent/'assets')"
Copy-Item "$assets\*.jpg" outputs\samples\
.venv\Scripts\python.exe run_images.py outputs\samples --out outputs\samples_result --name Anna
```

Expected: `bus.jpg` → "... nice beige shirt" (the man in the beige coat), `zidane.jpg` → "... black shirt".

✅ **Checkpoint:** the annotated images show the yellow torso area on the chest, and the color label
matches the clothing.

## Part 6: Live webcam

```powershell
.venv\Scripts\python.exe run_webcam.py
```

A window opens with your camera picture, boxes, keypoints, the torso area and the color label. The top
line shows FPS and the time per stage (YOLO, torso, color).

**Talk to it like to the robot.** Click into the **PowerShell window** (not the video window), type a
sentence and press Enter:

```
Hi Genie, my name is Anna
```

The program finds the name, analyzes the next 5 frames, and answers in the terminal and the video window:

```
heard: 'Hi Genie, my name is Anna' -> name: Anna
ROBOT: Hello Anna, nice to meet you! You have a nice dark blue shirt.   votes={'dark blue': 5}  (160 ms)
```

| Key (in the video window) | Action |
|---|---|
| `q` | quit |
| `t` | trigger without a name ("Hello! You have a nice ... shirt.") |
| `s` | save the current raw and annotated frame to `outputs\webcam` |

Useful options:

| Option | Effect |
|---|---|
| `--camera 1` | another camera (external USB webcam) |
| `--imgsz 320` | faster, slightly less accurate (`480` / `640`; 640 is the default) |
| `--every 3` | analyze only every 3rd frame (less GPU/CPU load) |
| `--model models/yolov8s-pose.pt` | bigger, more accurate model |
| `--width 640 --height 480` | lower camera resolution (more FPS on some webcams) |

Tips for good results:

- Stand **1–3 m** from the camera with your shoulders visible.
- Use even light. Strong colored or warm light can change the color name.
- Very close to the camera, the hips are not visible. The program then estimates the torso from the shoulder width.

✅ **Checkpoint:**

- The yellow torso area sits on your chest.
- The color label matches your shirt.
- Typing `my name is <your name>` gives a sentence with your name.

## Part 7: The robot app with the browser page

This is the same program the robot will run. Here it uses your webcam instead of the G2 head
camera, and prints the sentence instead of speaking it.

```powershell
.venv\Scripts\python.exe g2_app.py --source webcam
```

Open **http://localhost:5001** in your browser. You will see:

- the live annotated video,
- the last sentence in large green text,
- the JSON result,
- a text box: type `my name is Anna` and click **Send**. The **Trigger** button works without a name.

Typing into the PowerShell window works too.

| Option | Effect |
|---|---|
| `--mode on_demand` | no continuous analysis, only when triggered (like the robot's saving mode) |
| `--source outputs\samples` | use a photo folder instead of the webcam |
| `--source clip.mp4` | use a video file |
| `--port 0` | no browser page |

Every answer is saved in `outputs\app\results.jsonl`, plus an annotated `*_trigger.jpg`.

Other devices on the same Wi-Fi (for example your phone) can open `http://<laptop-IP>:5001`.
Windows may ask to allow Python through the firewall. `ipconfig` shows the IP address.

Stop with **Ctrl+C** in PowerShell.

✅ **Checkpoint:** the browser page shows the video, and **Send** with "my name is Anna" shows the
sentence on the page.

## Part 8: Accuracy test with your own labeled photos

1. Put 20–30 photos in `data\eval\`. Each should have one main person (the closest one is the one that counts). Include some under the lab lighting.
   `data\` is **not uploaded to GitHub**, because these are photos of real people.
2. Create `data\eval\labels.csv`, for example in Excel or Notepad:

   ```csv
   filename,upper_color,lighting,notes
   img01.jpg,dark blue,lab,hoodie
   img02.jpg,white,daylight,
   img03.jpg,pattern,indoor,checked shirt
   ```

   | Column | Values |
   |---|---|
   | `upper_color` | `black`, `gray`, `white`, `red`, `orange`, `yellow`, `green`, `cyan`, `blue`, `purple`, `pink`, `brown`, `beige`, optionally with `dark` / `light` in front, or `pattern` |
   | `lighting` | `lab`, `daylight`, `indoor` |

3. Run:

   ```powershell
   .venv\Scripts\python.exe eval_accuracy.py --data data\eval --out outputs\eval
   notepad outputs\eval\eval_report.md
   ```

The report shows:

- **base-color accuracy**: "dark blue" vs "blue" counts as correct;
- **full accuracy**, which includes dark/light;
- results per color and per lighting;
- the most common mistakes (label → prediction);
- timings and a table per photo.

Annotated images are in `outputs\eval\`.

✅ **Checkpoint:** `base accuracy XX%` is printed, and `eval_report.md` exists.

## Part 9: Tune the colors (optional)

All thresholds are in `configs\default.yaml`. Don't edit that file; make a copy, for example
`configs\my.yaml`, and change only what you need:

```yaml
color:
  v_black: 50          # darker shirts still count as "dark ..." instead of black
  pattern_share: 0.30  # report "pattern" less often
filters:
  white_balance: true  # warm-light correction (white vs beige)
```

Use it with `--config configs\my.yaml` in `run_images.py`, `run_webcam.py`, `g2_app.py` or
`eval_accuracy.py`. Then run Part 8 again to see whether the accuracy improved.

## Part 10: ROS 2 version (optional, for the simulation workflow)

Only needed to test the ROS 2 node without a simulator. It needs Docker Desktop.
See `docs/SETUP_LAPTOP.md`, section "Phase 2". The short version:

```powershell
docker build -f docker/Dockerfile.ros -t g2sc-ros:jazzy .
docker run --rm -v "${PWD}:/ws/g2-shirt-color" g2sc-ros:jazzy bash docker/ros_demo.sh outputs/samples continuous
```

## Troubleshooting

| Problem | Fix |
|---|---|
| `uv` is not recognized | Install uv (Part 0) and open a **new** PowerShell window |
| `torch.cuda.is_available()` prints False with an NVIDIA GPU | Update the NVIDIA driver (CUDA 13 needs driver ≥ 580). Repeat Part 2 line 2 with `--reinstall` |
| `Model file not found` | Run Part 3 |
| `cannot open camera 0` | Close Teams/Zoom/Camera app; try `--camera 1` |
| Only ~10 FPS | Many webcams deliver only 10 FPS in dim light at 1280x720. Add light or use `--width 640 --height 480`. The analysis itself takes about 30 ms per frame on an RTX 4060 |
| Typing a name does nothing | Type in the **PowerShell** window, not the video window, and press Enter. The sentence must contain "my name is …", "I'm …" or "I am …" |
| Browser page does not load | Check that `g2_app.py` is running and nothing else uses port 5001. Use `--port 5002` and open `http://localhost:5002` |
| Color is wrong under warm light | Keep `white_balance: true`. Make sure some background (wall) is visible, because the correction is calculated from the background |
| "I'm not quite sure, but…" | Less than 50 % of the torso has one color (stripes, print, open jacket). Expected behavior |
| "Please step a little closer" | No shoulders visible: you are too far, turned sideways, or the camera only sees your face |
