# Lab test: branch `feature/packman-dialogue` (2026-12-18)

**For:** Claude Code on the lab PC (`sf@Precision-5860-Tower`), working with the team member in the lab.
**Branch:** `feature/packman-dialogue` (tip `f32b623` when this file was written, plus this file). It holds all three features:

| Feature | Code | Commits |
|---|---|---|
| New Llama rules ("Packman" dialogue: intent routing, presets, visitor name, no camera data in general prompts) | `g2-shirt-color/g2_shirt_color/intents.py`, `llm.py`, `llm_bridge.py`, `g2_app.py --dialogue llama` | `ae1350d`, `f32b623` |
| Robot wave after the greeting (hook, safety gate, backends) | `g2-shirt-color/g2_shirt_color/gesture.py`, `g2_app.py --gesture …`, `llm_bridge.py --gesture …` | `98cfa4f`, `435aff3` |
| YOLO garment recognition (t-shirt / long-sleeved / sleeveless / jacket / top) | `g2-shirt-color/g2_shirt_color/garment.py`, `configs/default.yaml` → `garment:` | `b219b75`, `88d6efb` |

`main` has only the wave hook. **Everything below must run from this branch.**

## 0. Rules for Claude Code (read first)

- Read `docs/LAB_PC_SYSTEM_MAP.md` and `g2-shirt-color/docs/plans/2026-12-18-lab-camera-plan.md` section 1 (rules). They still apply.
- **The robot moves only in step 4.3**, and only after the team member says go, with a person at the emergency stop and nobody within reach of the arms. Every other step only reads the camera or runs the simulation.
- `g2_demo.sh` never moves the robot. Do **not** add `--gesture` to it.
- Do not delete or recreate the containers `g2dev` or `geniesim3`.
- Privacy (public repo): no pictures, no people's names, no passwords in commits. Results stay in `~/g2_lab_results/`.
- Push only when the team member says so. Record everything in `g2-shirt-color/docs/reports/2026-12-18-lab-packman-dialogue.md`.

## 1. Get the branch on the lab PC (host)

```bash
cd ~/Agibot-G2
git status -sb                                   # must be clean; if not, ask before touching anything
git fetch origin
git checkout feature/packman-dialogue            # first time: git checkout -b feature/packman-dialogue origin/feature/packman-dialogue
git pull --ff-only
git log -1 --oneline                             # expect f32b623 or newer
```

Ollama on the host (the Llama for both paths):
```bash
systemctl is-active ollama || sudo systemctl start ollama
curl -s http://127.0.0.1:11434/api/tags | grep -o '"llama3.3:70b"'   # model must be listed
```

## 2. Unit tests (no robot, no sim; ~1 min)

The host has no `python3-yaml`; run the tests in the Genie Sim container with the project venv. First copy the branch into the container (the container runs a **copy**, `/workspace/g2sc`):

```bash
cd ~/Agibot-G2/g2-shirt-color
bash sim/lab_start.sh --container-only           # starts geniesim3 if needed (no demo)
bash sim/copy_to_container.sh geniesim3          # copies this branch to /workspace/g2sc
docker exec -u 1000 -e HOME=/home/isaac-sim -w /workspace/g2sc geniesim3 bash -lc \
  '.venv-sim/bin/python -m pytest -q tests'
```
Expected (laptop result): **334 passed, 1 skipped**. New test files: `test_dialogue_packman.py` (109), `test_garment.py`, `test_gesture.py` (17), `test_g2_app_dialogue.py` (1, ~18 s).

Gestures sim app tests (optional):
```bash
docker exec -u 1000 -e HOME=/home/isaac-sim -w /workspace/g2gestures geniesim3 bash -lc \
  '/workspace/g2sc/.venv-sim/bin/python -m pytest -q tests'
```

## 3. Simulation: full launcher test (`sim/demo_full.sh` via `sim/lab_start.sh`)

On the host, `demo_full.sh` runs `sim/lab_start.sh --demo full …`, which: starts `geniesim3`, does `git pull --ff-only` **on the current branch**, copies the code to `/workspace/g2sc`, then runs `demo_full.sh` inside with `docker exec -it`. Run all of these **in a real terminal** (needs a TTY). Ctrl+C stops only what the script started.

| # | Command (host, in `~/Agibot-G2/g2-shirt-color`) | What it tests | Expected |
|---|---|---|---|
| 3.1 | `bash sim/demo_full.sh --check` | launcher checks only (S0): container, venv, ROS, YOLO model, Ollama + model, GPU | all checks OK, exits; nothing starts |
| 3.2 | `bash sim/demo_full.sh --check --dialogue-check` | the same + **real Llama** dialogue check (`scripts/llm_dialogue_check.py`, a few minutes) | `RESULT` line with all PASS; FAIL lines printed if any. Log: `outputs/check_<time>/dialogue_check.log` (in `~/geniesim_workspace/genie_sim/g2sc/`) |
| 3.3 | `bash sim/lab_start.sh --demo full --scene basic --gesture dry-run` | **full demo**: Isaac Sim + camera + YOLO (garments) + Llama Packman + dashboard + wave hook (log only) | Isaac Sim window with 3 people; dashboard `http://localhost:8080`; `llm.log` tags `GREETING` / `PRESET` / `LLM` / `FALLBACK` |
| 3.4 | `bash sim/lab_start.sh --demo full --scene basic --no-llm` | fallback without Llama (YOLO + template answers) | demo runs, template answers |
| 3.5 | `bash sim/lab_stop.sh` | stop the container at the end | container stopped |

### 3.3 conversation to type (dashboard question box)

Or from a container shell (`bash sim/lab_terminal.sh`):
`ros2 topic pub --once /shirt_color/utterance std_msgs/msg/String "{data: 'Hi, my name is Anna'}"`

| Say | Expected answer | `llm.log` tag |
|---|---|---|
| `Hi, my name is Anna.` | `Hello, Anna, nice to meet you! My name is Packman! …<color> <garment>!` (one of 3 presets) | `GREETING`; with `--gesture dry-run` also a wave decision line |
| `How has your day been?` | one of 2 fixed answers with "Anna" | `PRESET` |
| `Who is Donald Trump?` | 1–2 sentences, neutral, **no clothing words** | `LLM` |
| `What color is my shirt?` | names the shirt color / garment from YOLO | `LLM` (visual) |
| `Tell me a joke.` | short joke, no clothing | `LLM` |
| `Hey, I'm Max.` | new greeting with "Max"; history cleared | `GREETING` |
| `How was your day?` | preset with "Max" (not Anna) | `PRESET` |
| `Hi, I'm Max. What is the capital of Germany?` | greeting + "Berlin" | `GREETING` + `LLM` |

Check in the garment wording: t-shirt / long-sleeved top / sleeveless top / jacket / top match what the sim people wear. "suit" never comes from vision (known limit).

### 3.6 Sim wave over UDP (optional, GPU memory permitting)

Llama 70B + two Isaac Sims may not fit (see `docs/USABILITY_TEST_FULL_DEMO.md`). Try only after 3.3 works:
```bash
bash ~/Agibot-G2/g2-gestures/demo_robot_omnihand.sh --gesture arm_wave      # terminal 1: does the sim hand wave alone?
bash ~/Agibot-G2/g2-gestures/demo_robot_omnihand.sh                          # terminal 1: app waiting for UDP 47121
bash sim/lab_start.sh --demo full --scene basic --gesture udp                # terminal 2: greet -> sim robot waves
```

### 3.7 Known sim issue to watch: the G2 robot disappears

See `docs/reports/2026-12-17-packman-launcher-and-robot-disappearance.md` (not yet pushed; only on the laptop). Leading hypothesis: `spawn_people_publish.py` unloads a "physics" payload on `/genie` itself. Evidence to collect (read-only):
```bash
grep -n "physics payload unloaded" ~/geniesim_workspace/genie_sim/g2sc/outputs/full_demo_*/sim.log | tail -3
docker exec geniesim3 grep -n payload /geniesim_assets/robot/G2_omnipicker/robot_fix.usda | head
```
If the logged list contains `/genie`, write it in the report.

## 4. Real robot

### 4.1 Lab script with Packman Llama + garments (never moves the robot)

Script **downloaded from the branch** and told to check out the branch inside `g2dev`:
```bash
G2_BRANCH=feature/packman-dialogue bash <(curl -fsSL https://raw.githubusercontent.com/PasisHMM/Agibot-G2/feature/packman-dialogue/g2-shirt-color/lab_g2/g2_demo.sh)
```
Variants (put the variables in front of the same command):

| Variant | Prefix |
|---|---|
| Face-based exposure profile | `G2_APP_CONFIG=configs/robot_face_exposure.yaml` |
| Old fixed sentence only (no Llama) | `G2_DIALOGUE=template` |
| Other model | `G2_LLM_MODEL=llama3.2:3b` |
| Wrong network card picked | `G2_IF=enp5s0` |

Options after the closing bracket: `--stop`, `--collect`, `--no-pull`, `--keep`.

Expected:
- **P7.1** prints `code: branch feature/packman-dialogue at f32b623` (or newer). If it says `main`, stop: the branch was not used.
- **P8.0** `Llama llama3.3:70b ready` (else only a warning; presets still work).
- **P8.5** `ROBOT: Hello, <name>, nice to meet you! My name is Packman! … <color> <garment>!`
- On the web page `http://localhost:5001`: the conversation from 3.3. The script asks for the real color only for greetings and clothing questions.
- Results: `~/g2_lab_results/G2_results_<time>.tar.gz`.

### 4.2 Wave dry run on the robot (no motion)

Stop the lab script program first (`… g2_demo.sh) --stop` or answer "Finish" with `--keep` off). Then inside `g2dev`:
```bash
docker start g2dev
docker exec -it g2dev bash -lc 'source ~/.cache/agibot/app/env.sh && cd /root/g2_code/Agibot-G2/g2-shirt-color && \
  git rev-parse --abbrev-ref HEAD && \
  python3 g2_app.py --source g2 --tts print --asr none --dialogue llama --save-raw --gesture dry-run'
```
If `python3` fails with `XML_SetHashSalt16Bytes`, add `export LD_PRELOAD=/usr/lib/x86_64-linux-gnu/libexpat.so.1 &&` after `source …env.sh &&`.

Type `my name is Anna` (terminal or web page `http://localhost:5001`). Expected:
- person ≥ 1.5 m away: `[gesture] wave for Anna: START (ok)`;
- closer: `skip (person too close …)`; no depth: skip;
- second greeting within 15 s: `skip (cooldown …)`.
- `results.jsonl` → `gesture.distance_m`, `dialogue.intent`.

### 4.3 Wave connected to the lab's wave code (ROBOT MOVES)

Only after the lab wave code is committed as `g2-shirt-color/robot/lab_wave.py` (function `wave()`) or `robot/lab_wave.sh` — see lab plan Part E (E1–E2). Team member says go; person at the emergency stop; nobody within reach; the greeted person ≥ 1.5 m away.
```bash
# python backend
python3 g2_app.py --source g2 --tts print --asr none --dialogue llama \
  --gesture python --gesture-python robot/lab_wave.py:wave --gesture-confirm-estop
# or command backend
python3 g2_app.py --source g2 --tts print --asr none --dialogue llama \
  --gesture command --gesture-cmd "bash robot/lab_wave.sh" --gesture-confirm-estop
```
(same `docker exec … env.sh && cd …` wrapper as 4.2). Expected: greeting printed, then one wave; next greeting within 15 s → `skip (cooldown …)`. Ctrl+C ends; arm back in a safe pose.

Robot speech instead of print (optional): `--tts gdk`.

### 4.4 Llama dialogue check against the real model (no camera)

Already part of 3.2. Stand-alone, in the sim container:
```bash
docker exec -u 1000 -e HOME=/home/isaac-sim -w /workspace/g2sc geniesim3 bash -lc \
  '.venv-sim/bin/python scripts/llm_dialogue_check.py --host http://127.0.0.1:11434'
```
Read the printed answers too (accuracy, neutrality, ≤ 2 sentences). JSON log: `outputs/llm_dialogue_check_<time>.json`.

## 5. Record in the report

- Branch and commit used on the host, in `g2dev` (P7.1 line) and in `/workspace/g2sc`.
- `pytest` counts (step 2).
- 3.1 / 3.2 results; `dialogue_check.log` RESULT and FAIL lines.
- 3.3: each answer and tag from the table; garment words vs. what the sim people wear; whether the G2 robot stayed visible (3.7 evidence).
- 4.1: P8.5 sentences (names replaced by `person1`, `person2`…), real colors, correct/total; latency of Llama answers.
- 4.2 / 4.3: distances, START/skip reasons, anything unexpected in the motion.
- Open issues: suit never detected; router quality on unseen phrasings.

## 6. End of session

- [ ] Robot arm in a safe pose; `g2_app.py` stopped (Ctrl+C / `--stop`).
- [ ] `bash sim/lab_stop.sh` if the sim is not needed any more.
- [ ] `git status`, `git diff --cached --stat`: no pictures, names, credentials.
- [ ] Commit the report on `feature/packman-dialogue`; push only with the team member's OK.
- [ ] Decide with the team: merge `feature/packman-dialogue` into `main`? (The lab script's default URL and `G2_BRANCH` default to `main`.)
