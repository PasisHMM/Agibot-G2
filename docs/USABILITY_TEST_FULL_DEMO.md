# Usability test: full demo with all people and Llama

**Goal:** check that the whole chain works on the lab PC: Isaac Sim scene with 6 people → robot camera → YOLO shirt
colors → Llama answers questions about what the robot sees.

**Where:** lab PC (`Precision-5860-Tower`). **Time needed:** about 10 minutes.

Write down for each step: ✅ works / ❌ doesn't work, the time it took, and anything strange.

---

## Before you start

| Check | Command (normal terminal) | Expected |
|---|---|---|
| Ollama service is running | `systemctl is-active ollama` | `active` |
| Llama is on the disk | `ollama list` | a line `llama3.3:70b … 42 GB` |
| No other demo is running | look at open terminals | if a demo is running, press **Ctrl+C** in its terminal first |

Ollama starts by itself when the PC boots. Nothing has to be downloaded.

---

## Step 1: start the demo

```bash
cd ~/Agibot-G2 && bash g2-shirt-color/sim/demo_full.sh --scene extended
```

- `--scene extended` = the scene with the most people (6).
  - Other scenes: `basic` (3 people), `group` (5 in view), `distance_eval` (6, at different distances).
- Llama is **on by default**, so no extra option is needed (`--no-llm` would switch it off).
- Optional, to move the camera with the mouse in the Isaac Sim window:
  ```bash
  cd ~/Agibot-G2 && bash g2-shirt-color/sim/demo_full.sh --scene extended --camera virtual --camera-mode manual
  ```

**What appears and where:**

| Time after start | Where | What you should see |
|---|---|---|
| 0–1 min | terminal | lines starting with `S1`, `S2`, … (start-up steps). A line names the scene and its 6 people with their shirt colors. |
| 1–3 min | new **Isaac Sim window** | a room with 6 people standing, arms down. The first start after a reboot can take longer (shaders are prepared). |
| up to ~2 min more | terminal | Llama warm-up: it loads into the GPU (~1–1.5 min the first time after a reboot), then `Llama: ROBOT (LLM, … ms): Ready.` |
| | terminal | `S8 llm bridge ready: backend=ollama … model=llama3.3:70b ok=True` |
| | terminal | `S6 dashboard: http://127.0.0.1:8080` |
| end of start-up | terminal | a box with `RUNNING scene=extended … LLM=on (ready=1)`, plus the dashboard link, commands and the logs folder |

✅ **Pass:** the Isaac Sim window shows 6 people, and the terminal shows `RUNNING … LLM=on (ready=1)`.

A warning `only ~5000 MiB GPU memory free` is **normal**: Llama uses most of the GPU memory.

---

## Step 2: see YOLO working

Open **http://127.0.0.1:8080** in a browser (the dashboard).

| Dashboard part | What you should see |
|---|---|
| Camera picture | the robot's camera view, with boxes around people and their shirt color written on them |
| People list | each person with a color and confidence, and which one is the "target" |
| FPS / latency | numbers that change (YOLO is running) |
| Llama status | ready |
| Camera buttons | `◀ left`, `right ▶`, `▲ up`, `▼ down`, `reset`, modes (`manual`, `sweep`, `360° spin`, `static`). Pressing them turns the robot's camera; the Isaac Sim view and the camera picture both change. |

✅ **Pass:** boxes and colors appear on people and update while the camera moves.

---

## Step 3: ask Llama questions

### Option A: dashboard (easiest)

Type in the box under the camera picture (placeholder "What can you see in front of you?") and press **Ask**. The
answer appears in the conversation area of the dashboard.

### Option B: terminal inside the container

1. Open a terminal **inside the container** (normal PC terminals can't see the robot's topics):
   ```bash
   cd ~/geniesim_workspace/genie_sim && geniesim docker5.1 into
   ```
2. In it, start watching the answers:
   ```bash
   ros2 topic echo /llm/response
   ```
3. Open a **second** container terminal (same command as step 1) and send a question:
   ```bash
   ros2 topic pub --once /shirt_color/utterance std_msgs/msg/String "{data: 'Hello, my name is Anna'}"
   ```
   The answer appears in the first terminal, and also in the dashboard.

### Questions to try

| # | Question | Expected answer | Expected time |
|---|---|---|---|
The robot is called **Packman**. Fixed answers (presets) rotate between a few wordings.

| # | Question | Expected answer | Expected time |
|---|---|---|---|
| 1 | `Hi, my name is Anna` | one of: `Hello, Anna, nice to meet you! My name is Packman! You have nice <color> <garment>!` / `… I like your <color> <garment>!` / `… Your <color> <garment> suits you well!` (color and garment YOLO sees on the person in front) | instant (preset, no Llama) |
| 2 | `Hey, I'm Tom` | same, with Tom (Tom replaces Anna as the current visitor) | instant |
| 3 | `How has your day been?` | `It was nice, Tom, I just stood here and spoke to other visitors.` or `Thank you for asking, Tom! But nothing special happened today.` | instant (preset) |
| 4 | `What color is my shirt?` | the color YOLO sees | 4–6 s (Llama with camera data) |
| 5 | `Who is Donald Trump?` | one or two short, neutral sentences; **no clothing** | 4–6 s (Llama without camera data) |
| 6 | `Tell me a joke.` | a short joke, no clothing | 4–6 s |

If the camera sees **several** people, the greeting uses the YOLO "target" person; with no target it says it is not
sure which one is you. If YOLO has no fresh data (camera paused or nobody in view), the greeting has no compliment.
Torso not visible: "Please step a little closer so I can see you."

✅ **Pass:** questions 1–3 give the presets with the right name and a real color, and questions 4–6 get sensible,
short answers within a few seconds; 5 and 6 never mention clothing. `llm.log` tags: `GREETING`, `PRESET`, `LLM`.

---

## Where the results are saved

Every run gets its own folder:
`~/geniesim_workspace/genie_sim/g2sc/outputs/full_demo_<date>_<time>/`

The time in the folder name is in UTC, one hour behind the lab clock.

| File | What's in it |
|---|---|
| `llm.log` | every question and answer, with the type: `GREETING` (fixed rule), `LLM` (Llama), `FALLBACK` / `ERROR` (problems) |
| `conversations.jsonl` | the conversation, one line per question. It's created only after the first question. |
| `llm_check.log` | Llama warm-up result at start (`Ready.` = OK) |
| `yolo.log` | YOLO (people and shirt colors) |
| `sim.log` | Isaac Sim |
| `dashboard.log` | the dashboard |
| `perception.jsonl`, `metrics.csv` | what YOLO saw, frame by frame |
| `annotated_frames/`, `raw_frames/` | saved camera pictures |

---

## Stopping

Press **Ctrl+C** in the terminal where the demo was started. Llama stays loaded in the GPU for 30 minutes, then
unloads by itself. To free the GPU right away:
```bash
ollama stop llama3.3:70b
```

---

## If something goes wrong

| Problem | What to do |
|---|---|
| `LLM=off` or `ready=0` in the RUNNING box | Check `systemctl is-active ollama` and `ollama list`. Restart with `sudo systemctl restart ollama`, then restart the demo. |
| Questions get no answer | Look at `llm.log` in the run folder. No line for your question = it didn't arrive. Use the dashboard, or make sure the `ros2` command was typed **inside the container**. |
| `ros2 topic pub` only says `Waiting for at least 1 matching subscription(s)...` | You're in a normal PC terminal. Use `geniesim docker5.1 into` first. |
| Answers take a minute or more | `ollama ps` should show `100% GPU`. If not, close other Isaac Sim windows, run `ollama stop llama3.3:70b`, and restart the demo. |
| No boxes / colors in the dashboard | `yolo.log`; YOLO restarts itself if camera frames stop (`restarting the YOLO node`) |
| Isaac Sim crashes with a "CUDA error" | GPU memory is full: don't run two Isaac Sims at the same time as Llama |

More about Llama: `docs/OLLAMA_LLAMA.md`.

---

## Test record

| Step | ✅ / ❌ | Time | Notes |
|---|---|---|---|
| Before you start | | | |
| 1. Demo starts, 6 people, `LLM=on (ready=1)` | | | |
| 2. Dashboard shows boxes and colors | | | |
| 3.1 Greeting Anna | | | |
| 3.2 Greeting Tom | | | |
| 3.3 How has your day been | | | |
| 3.4 What color is my shirt | | | |
| 3.5 Who is Donald Trump | | | |
| 3.6 Tell me a joke | | | |
| Stopping with Ctrl+C | | | |

Tester: ____________  Date: ____________
