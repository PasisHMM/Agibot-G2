# Lab tutorial: Isaac Sim + YOLO + local Llama (G2 shirt-color demo)

Branch `feature/isaac-sim-llama-integration`. Research goal: LLM-driven human–robot interaction with YOLO-based
visual perception in NVIDIA Isaac Sim.

```text
Isaac Sim camera (640x400) --ROS 2--> ros2_node.py (YOLO-pose + torso + color) --/shirt_color/result--> llm_bridge.py --> /llm/response
          ^ camera control (UDP / ROS 2)                     | /shirt_color/annotated                     (Ollama, llama3.2:3b)
          +---- camera_teleop.py / dashboard.py <-----------+-------------------- dashboard.py (http://127.0.0.1:8080)
```

Nothing in this tutorial talks to the physical robot. The camera control moves only the **simulated** camera or the
simulated robot model.

- **HOST** = a normal terminal on the lab PC.
- **CONTAINER** = a terminal inside the Genie Sim container (`geniesim docker5.1 into`).
- `$G2SC` = the project folder that the container sees. With `lab_start.sh`, the HOST copy is `<Genie Sim folder>/g2sc`
  and the CONTAINER path is `/workspace/g2sc` (if the repo already lives inside the Genie Sim folder, it is used in place).

Status of every part (what was tested before the lab day) is in
`docs/reports/2026-12-14-isaac-sim-llama-integration.md`. In short: logic, mocks and the dashboard page were tested on
the laptop; **Isaac Sim, the animation, the camera control inside Isaac Sim, real Llama answers and GPU use were not run
yet**.

---

## Quick path (if you have 10 minutes)

```bash
# HOST
cd ~/Agibot-G2 && git fetch origin && git checkout feature/isaac-sim-llama-integration && git pull --ff-only
OLLAMA_HOST=127.0.0.1:11434 ollama serve &          # skip if Ollama already runs (S8)
ollama pull llama3.2:3b                             # once, 2.0 GB
bash g2-shirt-color/sim/demo_full.sh --scene basic  # starts the container and everything inside it
# open http://127.0.0.1:8080   -  stop with Ctrl+C
```

Minimal fallbacks:

```bash
bash g2-shirt-color/sim/demo_full.sh --scene basic --no-llm                # YOLO only
bash g2-shirt-color/sim/demo_full.sh --scene basic --no-llm --animation none --no-dashboard   # oldest working path
bash g2-shirt-color/sim/lab_start.sh                                        # the old demo_around.sh (unchanged)
```

---

## S0 — Environment verification (HOST, 5 min)

```bash
nvidia-smi --query-gpu=name,memory.total,memory.used,driver_version --format=csv
docker ps --format '{{.Names}}'          # geniesim3 if it is already running
which geniesim ollama
cd ~/Agibot-G2 && git status -sb         # local changes? commit or stash them before switching branches
git fetch origin && git checkout feature/isaac-sim-llama-integration && git pull --ff-only
```

Checks only (container started if needed, nothing else launched):

```bash
bash ~/Agibot-G2/g2-shirt-color/sim/demo_full.sh --check
```

✅ Expected (lines from `[full]`): `OK container ...`, `OK GPU: <name>, <MiB>, ...`, `OK Python environment .venv-sim`,
`OK YOLO weights`, `[env] python ... torch ... cuda_available=True device=<GPU>`, and either `OK Llama: ROBOT (LLM, ...)`
or a warning that explains why Llama is not ready. The details are in `outputs/check_<time>/environment.json`.

❌ `cuda_available=False`: YOLO runs on the CPU (slower, still works). Note it in the results.
❌ `.venv-sim` dependencies missing: the script does **not** delete anything. Rebuild with
`mv .venv-sim .venv-sim.old && bash sim/setup_venv.sh` (CONTAINER, in `$G2SC`; needs internet).

## S1 — Isaac Sim startup

```bash
bash ~/Agibot-G2/g2-shirt-color/sim/demo_full.sh --scene basic
```

The HOST call runs `sim/lab_start.sh --demo full ...`: starts `geniesim3` with a window (or reuses it), `git pull`,
copies the code into the container if needed, then runs `sim/demo_full.sh` inside. Inside the container you can call
`bash sim/demo_full.sh --scene basic` directly.

✅ `[full] OK S1-S3 Isaac Sim scene running` and the Isaac Sim window shows the robot and the people.
The first start builds the shader cache (up to 15 min); later starts take ~1 min.
❌ The script prints the last 60 lines of `sim.log` (full log in the output folder). See the troubleshooting table.

## S2 — Human scene and natural poses

Look at the `[g2sc-sim]` lines printed by the script:

| Line | Meaning |
|---|---|
| `person i: ... recolored n of m meshes` | character loaded, shirt recolored |
| `animation: idle graph applied to 3 character(s)` | the idle animation was attached — **check the arms in the window** |
| `animation: FAILED ... -> DEGRADED MODE: characters stay in T-pose` | animation not available; demo still works (YOLO found the T-pose people before) |
| `scene basic: 3 of 3 people loaded` | all people placed; ground truth written |

Objective check: the dashboard column **arms** (from YOLO keypoints) shows `arms_down` when the arms hang down and
`t_pose` for a T-pose. The evaluation counts this (`arm_pose` in `evaluation_summary.json`).

Scenes: `--scene basic` (3 people), `extended` (6), `group` (5 people in view at once, static camera), `distance_eval`
(red and blue at 1.5 / 2.5 / 3.5 m). Own scene: copy a file from `configs/scenes/`, change it, pass `--scene path.json`.
Lighting: `--lighting default|bright|dim|warm|side`. No animation: `--animation none`.

## S3 — Camera rendering / S4 — ROS 2 image publishing

✅ `[full] OK S4 camera topic: average rate: <10-30>`.
Manual check (CONTAINER, `source /opt/ros/jazzy/setup.bash`):

```bash
ros2 topic list | grep -E 'genie_sim|shirt_color|llm|g2sc'
ros2 topic hz /genie_sim/head_front_camera_rgb
```

❌ No frames: see "ROS 2 topic unavailable" below. Offline fallback (no ROS needed):

```bash
cd $G2SC && bash sim/omni_run.sh sim/spawn_people_publish.py --scene basic --no-ros --save-every 30 --frames 900 --out outputs/sim_png
.venv-sim/bin/python run_images.py outputs/sim_png --out outputs/sim_png_result
```

## S5 — YOLO inference

✅ `[full] OK S5 perception results: 1 people: ['red'] fps 9.7` and `YOLO device: cuda:0` in the next lines.
Check by hand: `ros2 topic echo --once /shirt_color/result` — the key `perception` holds the schema below.

## S6 — Live annotated visualization

Open **http://127.0.0.1:8080** in the lab PC's browser. Header dots: camera / YOLO / sim control / Llama (green = OK).
The image shows boxes, `#track color share% d<detection conf> c<color conf>`, the torso polygon, `TARGET`, FPS and
latency. Fallback: `ros2 run rqt_image_view rqt_image_view /shirt_color/annotated` (started automatically when installed).
Overlay elements can be switched off in `configs/default.yaml` → `annotate:`.

## S7 — Manual camera control

Any of these (all move only the simulated camera):

```bash
# CONTAINER, in $G2SC: keyboard in a terminal (no conflict with Isaac Sim keys)
python3 camera_teleop.py            # A/D or arrows turn, W/S tilt, R reset, Space pause, M manual, G sweep, O spin, T static, 0-9 look at person
python3 camera_teleop.py look 1     # one command
# ROS 2
ros2 topic pub --once /g2sc/camera/cmd std_msgs/msg/String "{data: 'left 30'}"
ros2 topic echo /g2sc/camera/state
```

The dashboard has the same buttons and sliders. Optional: run `sim/spawn_people_publish.py` by hand with `--sim-keys`
for arrow keys inside the Isaac Sim window (not tested; not exposed by `demo_full.sh`). Camera kinds:
`--camera virtual` (default; independent virtual camera on a circle around the robot axis, with the real
intrinsics), `--camera mounted --mount-link /genie/head_link3` (attached to a robot link; it turns with the whole robot
model), `--camera robot` (the USD head camera prim). The real mount: see the `robot camera prim ...` / `robot link ...`
lines in `sim.log` and `robot_inspection` in `sim/scene_inventory.json`.

✅ `camera command 'left' -> yaw 5.0 ...` in `sim.log`; the image turns.

## S8 — Local Llama startup (HOST)

Ollama is the backend (no cloud, no API key). If `ollama` is installed:

```bash
OLLAMA_HOST=127.0.0.1:11434 ollama serve      # keep this terminal open (or: systemctl status ollama)
ollama pull llama3.2:3b                       # 2.0 GB, once
ollama run llama3.2:3b "Say ready"            # first load takes 10-60 s
```

Not installed: the official manual install is
`curl -fsSL https://ollama.com/download/ollama-linux-amd64.tar.zst | sudo tar x -C /usr` (needs sudo). Without sudo
(not verified): `mkdir -p ~/ollama && curl -fsSL https://ollama.com/download/ollama-linux-amd64.tar.zst | tar --zstd -x -C ~/ollama`,
then use `~/ollama/bin/ollama`. Larger model: `ollama pull llama3.1:8b` (4.9 GB) and `--model llama3.1:8b`.

The container uses host networking, so `http://127.0.0.1:11434` works from inside. Test from the CONTAINER:

```bash
cd $G2SC && .venv-sim/bin/python llm_bridge.py --check        # JSON health + "ROBOT (LLM, ... ms): ready"
```

❌ `cannot reach http://127.0.0.1:11434`: Ollama not running, or listening elsewhere → `--ollama-host http://<ip>:11434`.
❌ `model llama3.2:3b not pulled`: `ollama pull llama3.2:3b` on the HOST, or rerun the demo with `--pull-model`.

## S9 — YOLO–Llama integration

Ask in the dashboard box, or:

```bash
ros2 topic pub --once /shirt_color/utterance std_msgs/msg/String "{data: 'What can you see in front of you?'}"
ros2 topic echo /llm/response
```

Suggested questions: *What can you see in front of you? · How many people can you see? · What color is the shirt of the
person in front of you? · Is anyone wearing a blue shirt? · Who is standing closest to you? · What colors have you observed
so far? · My name is Anna. Can you tell me what color my shirt is?*

✅ Answers match the people table. "Closest" → it must say that no distance is measured (no depth in this setup). With
several people in view and "my shirt" → it should ask which person is speaking.
❌ Answer tagged `fallback` = Llama failed; the error is in the dashboard and `llm.log`. YOLO keeps running.
With `--no-llm` the old template sentence answers on `/shirt_color/sentence` (only one responder is active at a time).

Test Llama alone with recorded data (also on a laptop later):

```bash
.venv-sim/bin/python llm_bridge.py --ask "How many people can you see?" --perception outputs/full_demo_<time>/perception.jsonl
.venv-sim/bin/python llm_bridge.py --chat --perception outputs/full_demo_<time>/perception.jsonl
```

## S10 — Evaluation and export

Ctrl+C stops only the processes the script started and then runs `scripts/evaluate_sim.py` on the run. Suggested runs:

```bash
bash ~/Agibot-G2/g2-shirt-color/sim/demo_full.sh --scene basic --minutes 4
bash ~/Agibot-G2/g2-shirt-color/sim/demo_full.sh --scene extended --minutes 6
bash ~/Agibot-G2/g2-shirt-color/sim/demo_full.sh --scene group --minutes 3
bash ~/Agibot-G2/g2-shirt-color/sim/demo_full.sh --scene distance_eval --minutes 6
bash ~/Agibot-G2/g2-shirt-color/sim/demo_full.sh --scene distance_eval --lighting dim --minutes 6
```

Export (HOST or CONTAINER, in `$G2SC`):

```bash
bash sim/export_run.sh                       # newest run -> outputs/full_demo_<time>.tar.gz
bash sim/export_run.sh outputs/full_demo_<time> --no-frames    # small: logs, JSON, CSV only
```

Copy the archives to a USB stick / your laptop **before the lab access ends**.

### Results folder `outputs/full_demo_<time>/`

| File | Content |
|---|---|
| `environment.json` | GPU, driver, CUDA line, Python packages, torch CUDA, git commit |
| `scene_config.json`, `ground_truth.json` | scene and true colors / distances (evaluation only) |
| `sim.log`, `yolo.log`, `llm.log`, `dashboard.log`, `camera_bridge.log` | full logs |
| `sim/camera_state.jsonl` | camera yaw / pitch / mode + people in view (ground truth), 2 Hz |
| `raw_frames/`, `annotated_frames/` | every `--record-every` processed frame (limit `--max-frames`) |
| `perception.jsonl` | every perception record (schema 1.0) |
| `conversations.jsonl` | every question, the context given to Llama, the answer, latency, errors |
| `metrics.csv` | per frame: people, YOLO / torso / color / total ms, FPS |
| `evaluation_summary.json`, `evaluation_report.md`, `confusion_matrix.csv`, `evaluation_rows.csv` | accuracy, unknown rate, per color / distance, confusion matrix, latency |

Replay on a laptop without Isaac Sim: `python run_images.py <run>/raw_frames --out outputs/replay`, or
`python3 replay_publisher.py --source <run>/raw_frames` (ROS 2), or `llm_bridge.py --chat --perception ...`.

---

## Perception schema 1.0 (`/shirt_color/result` → key `perception`)

Backward compatible: all earlier keys of `/shirt_color/result` stay. Per person: `track_id` (tracker number, **not an
identity**), `shirt_color` (`unknown` if not reliable), `detection_confidence` (YOLO), `color_confidence` (heuristic
reliability 0–1, not a probability), `distance_m` (**null** unless a depth sensor measured it; never estimated, never
ground truth), `relative_position` (left / center / right in the image), `bearing_deg` (+ = right of the optical axis,
pinhole model fx = 304.3), `bounding_box` [x1, y1, x2, y2] px (origin top-left), `arm_pose`, `selected_target`.
Record: `timestamp` (UNIX s when analyzed), `frame_stamp` (sensor stamp, sim time), `source`, `num_visible`,
`selected_target_id`, `fps`, `timings_ms`. The LLM bridge marks data older than 3 s as stale and never describes it as current.

## GPU memory

Defaults: Isaac Sim and YOLO on the GPU, Llama 3.2 3B through Ollama on the GPU (~2-3 GB). If memory is short:

| Option | Effect |
|---|---|
| `--llm-cpu` | Llama on the CPU (Ollama `num_gpu: 0`); slower answers, Isaac Sim keeps its memory |
| `--yolo-device cpu` | YOLO on the CPU (lower FPS) |
| `--no-llm` | YOLO only |
| `--headless --no-viewer` | no render windows |

Measure, do not assume: `nvidia-smi` (HOST) while everything runs; `YOLO device:` in `yolo.log`; Ollama's
`loaded_models` (size_vram) in `llm_check.log`.

## Stop everything safely

Ctrl+C in the demo terminal (stops only its own processes). Stop Ollama with Ctrl+C in its terminal. The container keeps
running; stop it with `bash ~/Agibot-G2/g2-shirt-color/sim/lab_stop.sh`.

## Troubleshooting

| Problem | What to do |
|---|---|
| Vulkan / `vkCreateInstance failed` / renderer errors | Start the container with the `geniesim` CLI (GPU + display); `--headless` if no display |
| Black camera frames | Keep `--kit-dir /workspace/.kit` (set by the script); wait longer after the first start; check the lighting preset |
| Missing character assets (`could not load any of`) | Internet to the NVIDIA asset server; `omni_python sim/spawn_people_publish.py --list-characters`; set `"asset"` in the scene JSON |
| Animation fails / T-pose | `animation: FAILED <reason>` in `sim.log`; the demo continues in T-pose (degraded mode). `--animation none` to skip the attempt |
| ROS 2 topic unavailable | `ros2 daemon stop; ros2 daemon start`; same `RMW_IMPLEMENTATION` and `ROS_DOMAIN_ID` in every shell (start all from the container profile) |
| ROS 2 QoS incompatibility | Our node subscribes best effort (matches reliable and best-effort publishers); for `ros2 topic echo` add `--qos-reliability best_effort` |
| Colors swapped (red ↔ blue) | RGB/BGR: Isaac publishes `rgb8`, converted in `ros_image.image_to_bgr`; check `encoding` with `ros2 topic echo --once ... --no-arr` |
| Missing YOLO weights | `python3 scripts/download_models.py` |
| GPU out of memory | `--llm-cpu`, then `--yolo-device cpu`; close other GPU programs (`nvidia-smi`) |
| Ollama connection failure | `ollama serve` running? `curl http://127.0.0.1:11434/api/tags` on the HOST; `--ollama-host` |
| Llama model unavailable | `ollama pull llama3.2:3b` or `--pull-model` |
| Dashboard unavailable | `dashboard.log`; port busy → `--dashboard-port 8090`; fallback `rqt_image_view` + `ros2 topic echo /llm/response` |
| Camera control does nothing | `camera control: udp 127.0.0.1:47110` in `sim.log`? Another sim instance may hold the port; `python3 camera_teleop.py state` |
| A component crashed | The script restarts YOLO / Llama / dashboard / camera bridge up to 3 times and prints its last log lines |
