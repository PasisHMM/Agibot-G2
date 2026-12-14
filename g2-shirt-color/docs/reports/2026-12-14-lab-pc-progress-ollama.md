# Lab PC progress — 2026-12-14 (launch fixes + local Llama with Ollama)

Lab PC: `Precision-5860-Tower`, NVIDIA RTX 6000 Ada (48 GB), 250 GB RAM, checkout `~/Agibot-G2`, Genie Sim 3.5.0
in `~/geniesim_workspace/genie_sim` (container `geniesim3`).

**Status:** the full demo (Isaac Sim + YOLO + Llama 3.3 70B) runs and answers questions on the lab PC.
All changes are committed on local `main`. They are **not yet pushed to GitHub**; see "How to push" at the end.

## Commands

```bash
cd ~/Agibot-G2 && git pull --ff-only                                   # update from GitHub
cd ~/Agibot-G2 && bash g2-shirt-color/sim/demo_full.sh                 # Isaac Sim + YOLO + Llama
cd ~/Agibot-G2 && bash g2-shirt-color/sim/demo_full.sh --no-llm        # Isaac Sim + YOLO only
cd ~/Agibot-G2 && bash g2-shirt-color/sim/demo_full.sh --scene extended --camera virtual --camera-mode manual
cd ~/Agibot-G2 && bash g2-gestures/demo_gestures.sh --hand right       # gestures
```

### Asking the robot

The easiest way is the dashboard at **http://127.0.0.1:8080**: it has a question box, the conversation, the camera
image and the YOLO detections.

From a terminal, ROS commands must run **inside the container** (`cd ~/geniesim_workspace/genie_sim && geniesim docker5.1 into`).
On the host they only print "Waiting for at least 1 matching subscription(s)...", because the host has ROS 2 Humble
and the container has Jazzy.

```bash
ros2 topic echo /llm/response          # window 1: prints every answer
ros2 topic pub --once /shirt_color/utterance std_msgs/msg/String "{data: 'What can you see?'}"   # window 2: ask
```

`ros2 topic pub` only sends the question. The answer appears on `/llm/response`, and in
`outputs/full_demo_<time>/llm.log` and `conversations.jsonl`.

### Moving the camera

- Mouse drag in the Isaac Sim viewport (manual / static mode).
- The dashboard buttons.
- Inside the container: `docker exec -it -w /workspace/g2sc geniesim3 python3 camera_teleop.py`
  (A/D turn, W/S tilt, R reset, 0–9 look at a person).

## 1. Simulation would not launch

**Cause A: the scripts were not on `main`.** `demo_full.sh` and `g2-gestures/` existed only on
`feature/isaac-sim-llama-integration`, and the lab PC tracks `main`.
**Fix:** `main` fast-forwarded to the feature branch (17 commits, no conflicts).

**Cause B: container `geniesim3` was stopped** (`exited`). `geniesim docker5.1 up` refuses to start while it exists.
**Fix (`ce5228d`):**
- `sim/lab_start.sh`: runs `geniesim docker5.1 down` on a stopped container before `up`, and has a new
  `--container-only` option.
- `g2-gestures/demo_gestures.sh`: starts the container itself instead of failing.

## 2. No YOLO output with `--scene extended`

**Cause:** `ros2_node.py` received only the first camera frame. The topic kept publishing at ~59 Hz, but the ROS 2
(rclpy) multi-threaded executor stopped delivering frames, and nothing was logged. This is intermittent and not
specific to the scene.

**Fix (`fcd4f4a`):**
- `ros2_node.py`: camera watchdog. After 5 s without frames (parameter `stall_resubscribe_s`, `0` = off), it logs a
  warning and recreates the image subscription.
- `g2_shirt_color/pipeline.py`: `yolo.log` now shows the real YOLO device (`cuda:0`), not `cpu`.

**Checked:** 596 results in 20 s on the real camera; it recovered after a forced 8 s pause. Confirmed after a restart.

**Update (`07449e3`): re-subscribing is not enough.** After ~43 min of a later run, the node stopped receiving
camera frames again. The topic still reached other processes at ~50 Hz, but 75 re-subscribes in the stuck process got
nothing: its DDS connection itself stopped receiving. A fresh process always receives frames. Now, after
`stall_restart_after` (default 2) failed re-subscribes (~15 s), the node **restarts itself**:
- It uses `os.execv`: same pid, arguments and log files, but a fresh ROS 2 connection.
- `yolo.log` shows `camera frames did not come back ... -> restarting the YOLO node`.

Test: 22 s camera pause → re-subscribe ×2 → restart → 283 results after the pause. The hang is rare and random: 6 of 6
fresh starts on a continuous stream had none. Its exact cause in rclpy / Cyclone DDS is not found yet.

## 3. Manual camera snapped back to 0°

**Cause:** `sim/spawn_people_publish.py` rewrote the camera pose every frame from its own yaw (0°), overwriting
mouse drags in the viewport.

**Fix (`7d1df5e`):** in manual/static mode a drag of the virtual camera is adopted as the new yaw/pitch:
- `sim.log` shows `camera moved in the viewport -> yaw .. pitch .. (kept)`.
- The camera stays on the robot head.
- Dashboard / teleop commands continue from there.
- Sweep/spin are unchanged.

**Checked:** headless test plus a real mouse drag on the lab PC.

## 4. Local Llama with Ollama

### Installation

```bash
curl -fsSL https://ollama.com/install.sh | sh      # installs Ollama + systemd service 'ollama' (needs sudo)
ollama pull llama3.3:70b                           # 42 GB download
ollama list                                        # -> llama3.3:70b  a6eb4748fd29  42 GB
```

| What | Where / value |
|---|---|
| Ollama version | 0.40.22, `/usr/local/bin/ollama` |
| Service | systemd `ollama` (user `ollama`), enabled: starts at boot (`systemctl status ollama`) |
| Model files | `/usr/share/ollama/.ollama/models` (owned by the `ollama` user) |
| API | `http://127.0.0.1:11434`. The container uses `--network host`, so the demo reaches it directly. |
| Demo setting | `g2-shirt-color/configs/llm.yaml`: `ollama.model: llama3.3:70b`, `timeout_s: 120` |

### Choice of model

`llama3.3:70b` is the strongest Llama that runs well on this PC next to Isaac Sim:

| Model | Size | On the lab PC |
|---|---|---|
| `llama3.2:3b` (old default) | 2 GB | fast, weak answers. Use it on laptops: `--model llama3.2:3b` |
| `llama3.1:8b` | 4.9 GB | fallback if GPU memory gets too tight |
| **`llama3.3:70b`** | **43 GB** | 97% GPU / 3% CPU, about 10 s per answer |
| `llama4:scout` | 67 GB | does not fit in GPU memory; about 1/3 on CPU, too slow for a live demo |
| `llama4:maverick`, `llama3.1:405b` | 213–245 GB | too big for this PC |

### Config change (`85ad187`)

- `configs/llm.yaml`:
  - model `llama3.2:3b` → `llama3.3:70b`;
  - `timeout_s` 30 → 120 (the first load takes ~76 s);
  - notes on where Ollama keeps the model.
- `sim/demo_full.sh`: help text and messages for the new default.

### Measured with Isaac Sim + YOLO running

- **First question / warm-up:** ~76 s (model load). The model then stays loaded for 30 min (`keep_alive: 30m`).
- **Answers:** ~5–10 s (about 10 tokens/s). Example to "What can you see?" in 4.6 s:
  "I can see one person, who is currently visible and facing the camera, wearing a white shirt. ..."
- **GPU memory:** 47.1 of 49.1 GB used.
  - `demo_full.sh` prints a "only ... MiB GPU memory free" warning when Llama is already loaded. This is expected.
  - If Isaac Sim stutters with large scenes: `ollama pull llama3.1:8b` and run with `--model llama3.1:8b`, or use
    `--llm-cpu`.
- **Sim:** still ~131–137 fps. **YOLO:** on `cuda:0`, ~28–30 results/s.

## 5. Greeting rule and Llama speed

### Greeting (`6bcb5e1`)

"Hello, my name is X" or "Hello, I am X" (also "Hi" / "Hey", any letter case) gets exactly:

> Nice to meet you X, You have a nice _color_ shirt!

- **Only when YOLO is running and sending current data** (observation not older than `stale_after_s`, 3 s) with a
  measured shirt color.
- **Whose color:** with one visible person, that person; with several, YOLO's selected target.
- **Otherwise:** no YOLO data, old data, unknown color or unclear speaker → Llama answers normally (e.g. "I have no
  current visual observations ...").
- **Not written by Llama:** the bridge fills the sentence in from the YOLO data. That guarantees the exact wording and
  takes 0 ms instead of ~5 s.
  - `llm.log` shows `ROBOT (GREETING 0 ms): ...`; `conversations.jsonl` has `"meta": {"rule": "greeting"}`.
  - Switch off with `greeting_template: false` in `configs/llm.yaml` (then Llama answers greetings too).
- **Live test:** YOLO saw one person in green → "Nice to meet you Mike, You have a nice green shirt!".

### Is Ollama on the GPU?

Yes: `llama-server` holds ~41.5 GB of GPU memory. With `num_ctx: 4096`, `ollama ps` showed `3%/97% CPU/GPU`; with the
new `num_ctx: 3072` it shows `100% GPU`. Speed only went from 9.4 to 10.4 tokens/s, because the main brake is that the
GPU is shared with Isaac Sim, which renders as fast as it can (~100–130 fps, GPU ~70% busy).

Options to try:
- `demo_full.sh --max-fps 60`: new, off by default. Less GPU time for the sim, but the camera topic then runs at
  about half the sim rate, so YOLO gets fewer frames. Not measured yet.
- A smaller model, e.g. `--model llama3.1:8b`: many times faster, weaker answers.

Typical answer time with llama3.3:70b: 3–6 s for one or two sentences.

## Commits (local `main`, not yet on GitHub)

| Commit | What |
|---|---|
| `6833ba7` and 16 earlier | `feature/isaac-sim-llama-integration` (fast-forward) |
| `ce5228d` | Lab launch: restart a stopped geniesim3 container; gestures demo starts the container itself |
| `fcd4f4a` | YOLO node: camera watchdog; log the real YOLO device |
| `7d1df5e` | Sim: keep the head camera where it is dragged in the viewport |
| `aaeaf0f` | Report: lab PC launch fixes (earlier report, without Ollama) |
| `85ad187` | LLM: lab PC uses llama3.3:70b from the host Ollama service; 120 s timeout |
| `2d06777` | Report: lab PC progress with Ollama |
| `6bcb5e1` | LLM: fixed greeting from YOLO; num_ctx 3072 (100% GPU) |
| `07449e3` | YOLO node restarts itself when camera frames do not come back; optional `--max-fps` |
| (next) | Report update (this section) |

## How to push

The lab PC has no saved GitHub login and no git `user.name` / `user.email`; the commits use the repo author
`PasisHMM`.

```bash
cd ~/Agibot-G2 && git push origin main
```

- **Username:** your GitHub username.
- **Password:** a personal access token, not your GitHub password. Create one at https://github.com/settings/tokens:
  - a classic token needs the `repo` scope;
  - a fine-grained token needs `Agibot-G2` with **Contents: Read and write**.
- Nothing shows while you paste; press Enter.

The Ollama model is **not** in git (42 GB). On another PC: install Ollama and run `ollama pull llama3.3:70b`.
