# Lab PC session 2026-12-14: full handoff (for the next Claude Code session or another AI agent)

This file records everything done on the lab PC on 2026-12-14 in one Claude Code session: what the user asked, what
was found (with log excerpts), what was changed (files, commits), how it was tested, the state at the end, and what is
still open. Read section 0 and section 11 first.

Shorter reports from the same day, for details:
- `g2-shirt-color/docs/reports/2026-12-14-lab-pc-launch-fixes.md`: sections 2–4 below.
- `g2-shirt-color/docs/reports/2026-12-14-lab-pc-progress-ollama.md`: sections 2–7.
- `g2-shirt-color/docs/reports/2026-12-14-llama-response-time.md`: section 8.

---

## 0. State at the end of the session (TL;DR)

| Item | State |
|---|---|
| Git | Branch `main` in `~/Agibot-G2`, **28 commits ahead of `origin/main` (`da2f795`), NOT pushed**. The lab PC has no GitHub credentials, see §10. |
| Uncommitted | `g2-gestures/gesture_app.py`, `g2-gestures/gestures_core/isaac_rig.py`: gestures viewport fix, **in progress and not verified** (§9.3). |
| Full demo (Isaac Sim + YOLO + Llama) | Works; confirmed by the user ("it works perfectly"). |
| Greeting rule | Works; confirmed by the user. |
| Llama | `llama3.3:70b` installed in the host Ollama; **unloaded from GPU** at the end (`ollama stop`). It reloads automatically (~76 s) on the next demo start. |
| Gestures demo | The hand loads and gestures play (verified by logs). **The Isaac Sim viewport shows no hand yet**: lights + camera fix written, clipping fix written but untested. |
| Running processes | The user's own `gesture_app.py` (hand mode, PID 29526/29538 in the container, started 14:13) may still be running. No test processes of the agent are running. |

---

## 1. Environment

| What | Value |
|---|---|
| Host | `Precision-5860-Tower`, Ubuntu 24.04.2, kernel 6.8.0-149, user `sf` |
| CPU / RAM | Intel Xeon w7-2575X (22 cores / 44 threads), 250 GB RAM. CPU governor is `powersave` (Isaac Sim warns about it). |
| GPU | NVIDIA RTX 6000 Ada Generation, 48 GB (49140 MiB), driver 580.196.07, CUDA 13.0 |
| Disk | `/` 1.9 TB, ~1.6 TB free |
| Repo | `~/Agibot-G2`, remote `https://github.com/PasisHMM/Agibot-G2.git`. Folders `g2-shirt-color/` and `g2-gestures/`. |
| Genie Sim | `~/geniesim_workspace/genie_sim` (version 3.5.0); CLI `~/.local/bin/geniesim` |
| Container | `geniesim3` (image `registry.agibot.com/genie-sim/geniesim3:latest`), `--network host`, mounts `~/geniesim_workspace/genie_sim` at `/workspace` |
| Code inside the container | Copied by the launchers to `/workspace/g2sc` (shirt-color) and `/workspace/g2gestures`. Outputs on the host: `~/geniesim_workspace/genie_sim/g2sc/outputs/` and `.../g2gestures/outputs/`. |
| ROS | Container: ROS 2 **Jazzy**, `RMW_IMPLEMENTATION=rmw_cyclonedds_cpp`, `CYCLONEDDS_URI` localhost-only. Host: ROS 2 **Humble**, which cannot talk to the container (see §7). |
| Python envs | Container: `/workspace/g2sc/.venv-sim` (python 3.12, torch 2.11.0+cu130, ultralytics 8.4.145, pytest 7.4.4). Isaac Sim python: `omni_python` / `/isaac-sim/python.sh` (3.11). |
| Ollama | 0.40.22, `/usr/local/bin/ollama`, systemd service `ollama` (user `ollama`, enabled at boot), API `http://127.0.0.1:11434`, models in `/usr/share/ollama/.ollama/models` (not readable by `sf`) |
| Not installed | `gh` CLI, `bc`; `python3-yaml` on the host |
| Git identity | None configured. Commits used `git -c user.name=PasisHMM -c user.email=<repo author email from git log>`. |

---

## 2. Timeline of requests

1. "Tell me why I cannot launch the simulation" (the four lab commands), fix it, push it, send the launch line → §3.
2. "The simulation with more people didn't work … I cannot see the output from YOLO" (`--scene extended`) → §4.
3. "I cannot move the camera manually, it glitches and comes back to 0 degrees" → §5.
4. "Push the results on GitHub" → failed, no credentials (§10). The user pasted a GitHub token into the chat; the agent
   did not use it and advised deleting it. **That token must be considered leaked and should be revoked.**
5. "Put everything in a .md file, I'll push later" → report `aaeaf0f`. The user then asked to undo it and interrupted
   the undo; the file was kept.
6. "Here's the Llama I installed (Ollama install log). Is it the most powerful version? If not, reinstall" → §6.
7. "Proceed; also save Llama's location so it works with the simulation" → §6.
8. Demo output pasted (works); "the robot doesn't answer" → §7 (it did answer; the user was not watching `/llm/response`).
9. "Save progress in a new .md (with Ollama)" → report `2d06777`.
10. Greeting "Nice to meet you _Name_, You have a nice _color_ shirt!" only when YOLO is running; "is Ollama on the GPU,
    it feels slow" → §8, §4.3.
11. "Why does a non-template answer take 4637 ms? Does Ollama use the GPU?" → §8.2, report `d4527d9`.
12. Gestures demo: "I didn't see anything on the Isaac Sim screen" → §9.1–9.2.
13. "I just see the joint movements, but not the simulation scene" → §9.3 (in progress).
14. "Wait, do I need to download Llama again?" → no (§6.4).
15. This handoff report.

---

## 3. Launch failure (`demo_full.sh` / `demo_gestures.sh` not found, then container refused)

### 3.1 Symptom / evidence

- `ls g2-gestures` on `main`: no such directory. `demo_full.sh` was missing on `main`.
- `git ls-tree origin/feature/isaac-sim-llama-integration`: both existed only on that branch.
- `main` was an ancestor of the feature branch (fast-forward possible, 17 commits, 102 files, +11277 lines).
- After the fast-forward, `demo_full.sh --no-llm --check` failed:

```
[lab] starting the Genie Sim container (this can take a minute) ...
⚠️  Container geniesim3 exists (state: exited).
   Run geniesim docker5.1 down first.
[lab] ERROR: 'geniesim docker5.1 up' failed (see above)
```
- `docker ps -a`: `geniesim3 Exited (255) 13 days ago`.

### 3.2 Causes and fixes

| Cause | Fix | Commit |
|---|---|---|
| Scripts only on the feature branch | `git merge --ff-only origin/feature/isaac-sim-llama-integration` on `main` | (fast-forward, top `6833ba7`) |
| `geniesim docker5.1 up` refuses while a stopped container exists | `sim/lab_start.sh`: if the container exists but is not running → `geniesim docker5.1 down` (fallback `docker rm`) before `up` | `ce5228d` |
| Gestures launcher only failed with "container not running" | `g2-gestures/demo_gestures.sh` starts the container via `lab_start.sh --container-only` | `ce5228d` |
| — | New option `lab_start.sh --container-only` (start the container, run no demo) | `ce5228d` |

### 3.3 Verification

`lab_start.sh --no-pull --container-only` removed the old container and created a new one (`GENIESIM_READY`). Both
launchers then passed `--check` inside the container:
- shirt-color: container, Isaac Sim python, ROS 2 jazzy, GPU, `.venv-sim` created (first time), YOLO weights.
- gestures: URDF resolved (38 package:// URIs), 12 active + 7 passive joints, 14 gestures.

Note: run from a non-TTY shell (like an agent's), the host launchers end with `the input device is not a TTY` because
they use `docker exec -it`. To run checks without a TTY: `docker exec -u 1000 -e HOME=/home/isaac-sim -w /workspace/g2sc
geniesim3 bash -lc 'bash sim/demo_full.sh --no-llm --check'`.

---

## 4. No YOLO output with `--scene extended`

### 4.1 First diagnosis (commit `fcd4f4a`)

User command: `bash g2-shirt-color/sim/demo_full.sh --scene extended --camera virtual --camera-mode manual --no-llm`.

Evidence in `outputs/full_demo_20261214_120518/`:
- `perception.jsonl`, `metrics.csv` empty.
- `yolo.log`: `first frame: 640x400 encoding=rgb8 ...`, then nothing.
- `ros2 topic hz /genie_sim/head_front_camera_rgb` → 58.9 Hz; `/shirt_color/annotated` → no messages.
- YOLO node at 0 % CPU; `py-spy dump` (installed in the container at `/opt/pyspy`) showed all threads idle: the
  worker waiting for a new frame, the executor in `_wait_for_ready_callbacks`.
- A fresh test subscriber (BEST_EFFORT and RELIABLE) received ~59 frames/s, and a second `ros2_node.py` instance
  processed ~30 results/s with 6 people. So it was not the scene and not QoS.
- Basic scene earlier: 6511 results. Extended: 0.

Fixes in `fcd4f4a`:
- `ros2_node.py`: camera watchdog. If no frame arrives for `stall_resubscribe_s` (default 5.0; it must be a float in
  `--ros-args`, e.g. `0.0`) after frames were flowing, it warns and recreates the image subscription.
- `g2_shirt_color/pipeline.py`: `device_info()` reads `model.predictor.device`. With `device: auto`, Ultralytics moves
  only the predictor's copy to the GPU, so the old log said `cpu` while YOLO ran on `cuda:0`.

Tests: 596 results in 20 s on the real camera; recovery after a forced 8 s pause on a test topic. The user confirmed
it worked after restarting.

### 4.2 Second occurrence → process self-restart (commit `07449e3`)

In run `full_demo_20261214_130840`, after 77899 frames (~43 min, at 14:34:38) the node stopped receiving frames again:

```
[WARN] [shirt_color]: no camera frame for 5 s on /genie_sim/head_front_camera_rgb after 77899 frames -> re-subscribing (#1)
...
[WARN] [shirt_color]: no camera frame for 5 s on ... after 77899 frames -> re-subscribing (#75)
```
- The camera topic still delivered 404 frames in 8 s to a fresh process.
- `py-spy dump --locals`: the executor's wait set **contained** the image subscription; nothing became ready.
- Conclusion: the process's DDS reader stopped receiving data. Re-subscribing inside the same process does not help;
  a fresh process does.

Fix `07449e3`, `ros2_node.py`:
- After `stall_restart_after` (int, default 2) failed re-subscribes (~15 s total), the node calls
  `os.execv(sys.executable, [sys.executable] + sys.argv)`: same pid, arguments and log files, fresh rclpy context and
  DDS participant.
- `n_resub` resets on every received frame.
- Log line: `camera frames did not come back after N re-subscribes -> restarting the YOLO node (fresh ROS 2 connection)`.

Test (test topic `/stall_test/rgb`, 22 s pause):
```
first frame ... ; re-subscribing (#1) ; re-subscribing (#2)
[ERROR] camera frames did not come back after 2 re-subscribes -> restarting the YOLO node (fresh ROS 2 connection)
ready: ... ; first frame ...
results: 290, results after pause: 283
```
Frequency test: 6 of 6 fresh starts on a continuous 60 Hz stream had no hang (~1000 results each). **The root cause in
rclpy (MultiThreadedExecutor, Jazzy) / Cyclone DDS is still unknown**; the self-restart is a workaround.

### 4.3 Also in `07449e3`: optional sim fps limit

`spawn_people_publish.py --max-fps N` sleeps in the main loop; `demo_full.sh --max-fps N` passes it on. The default is
0 (unlimited, unchanged behaviour). Observed: the camera topic runs at about half the sim loop rate (sim ~120–137 fps,
camera ~59–67 Hz), so a cap of 60 would cut YOLO to ~15 results/s. Not measured with Llama yet.

---

## 5. Manual camera snapped back to 0° (commit `7d1df5e`)

- **Symptom:** in `--camera-mode manual`, dragging the camera in the Isaac Sim viewport flickered and returned to 0°.
- **Evidence:** `sim/camera_state.jsonl` showed yaw 0.0 the whole run, and `sim.log` had no `camera command` lines.
  `camera_teleop.py left 30` over UDP did turn the camera and it stayed there.
- **Cause:** `sim/spawn_people_publish.py` re-applied the controller's yaw/pitch to the camera prim every frame.
- **Fix:** `adopt_viewport_drag()`. In manual/static mode, if the virtual camera's world matrix differs from the one
  the script last wrote, its forward vector becomes the new yaw/pitch and `xformOpOrder` is reset to the script's
  single transform op. Log: `camera moved in the viewport -> yaw .. pitch .. (kept)`. Sweep/spin modes are unchanged.
- **Test:** headless sim with a hook running `TransformPrimCommand` to yaw 40°/pitch 20° at frame 150; it was still
  40° at frames 300 and 600. The user confirmed it worked with a real mouse drag after restarting.

---

## 6. Local Llama with Ollama (commit `85ad187`)

### 6.1 Installation (done by the user)

`curl -fsSL https://ollama.com/install.sh | sh` (needs sudo): installs `/usr/local`, user `ollama`, systemd service,
"NVIDIA GPU installed". No model was pulled at first (`ollama list` was empty).

### 6.2 Model choice

Sizes checked on ollama.com/library on 2026-12-14:

| Model | Size | On this PC |
|---|---|---|
| `llama3.2:3b` (old default) | 2 GB | fast, weak |
| `llama3.1:8b` | 4.9 GB | fallback |
| **`llama3.3:70b`** (chosen) | 42–43 GB | fits on the GPU next to Isaac Sim |
| `llama4:scout` | 67 GB | about 1/3 on the CPU, too slow |
| `llama4:maverick`, `llama3.1:405b` | 213–245 GB | unusable |

`ollama pull llama3.3:70b` → `llama3.3:70b  a6eb4748fd29  42 GB`.

### 6.3 Config (`g2-shirt-color/configs/llm.yaml`)

- `ollama.model: llama3.3:70b`, `ollama.host: http://127.0.0.1:11434` (the container uses host networking).
- `timeout_s: 120`: the first load measured 76 s.
- `num_ctx: 3072` (changed in `6bcb5e1`): with 4096, `ollama ps` showed 3–4 % on the CPU; with 3072, 100 % GPU.
- `keep_alive: 30m`.
- `demo_full.sh` help text and messages were updated.
- Tests: `tests/test_llm.py` asserts the default model `llama3.3:70b`; the fake-Ollama test passes `llama3.2:3b`
  explicitly.

### 6.4 Behaviour

- `ollama stop llama3.3:70b` only frees GPU memory; the files stay on disk.
- `demo_full.sh` warms the model up (`llm_bridge.py --check`, ≤240 s), so no new download is needed.
- With Llama loaded, `demo_full.sh` warns `only ~5463 MiB GPU memory free` (expected).

Measured with Isaac Sim + YOLO running:
- GPU memory 47.1 of 49.1 GB.
- Sim 131–137 fps.
- First load 76 s; warm "Ready." 0.3 s.

---

## 7. "The robot doesn't answer" (no code change)

- `ros2 topic pub /shirt_color/utterance ...` only sends the question. The answer is on `/llm/response`, also in
  `outputs/full_demo_*/llm.log` and `conversations.jsonl`. The logs showed answers in 4.6 s.
- Running `ros2 topic pub` **on the host** only printed `Waiting for at least 1 matching subscription(s)...`: the host
  has Humble and the container has Jazzy. Run ROS commands inside the container (`geniesim docker5.1 into`), or use the
  dashboard at `http://127.0.0.1:8080`.

---

## 8. Greeting rule and Llama speed

### 8.1 Greeting (commit `6bcb5e1`)

`g2_shirt_color/llm.py`:
- `_GREETING_RE`: `^\W*(hello|hi|hey)\b[\s,!.]*(there[\s,!.]*)?(my name is|my name's|i am|i'm|im)\s+<name>`.
- `greeting_name()`: capitalises the name and rejects `_NOT_NAMES` (fine, good, …).
- `greeting_answer()`: returns `"Nice to meet you {name}, You have a nice {color} shirt!"` only if
  `observation_status == "current"` (YOLO data ≤ `stale_after_s`, 3 s). The person is the only visible one, otherwise
  YOLO's `selected_target`. The color must be measured (`note` is None, color ≠ unknown).
- Otherwise → normal LLM answer.
- `LlmAgent.ask()` returns it without calling the backend: `meta={"rule":"greeting"}`, about 0 ms.
- Config: `greeting_template: true` in `llm.yaml` (`false` = Llama answers greetings too).
- `llm_bridge.py` logs these answers as `GREETING` (`answer_tag()`).
- Tests: `test_greeting_name_forms`, `test_greeting_answer_needs_current_yolo_color`,
  `test_agent_greeting_skips_llm_and_other_text_uses_llm`. Full suite: **137 passed**.
- Live check with the real perception: `GREETING 0 ms: Nice to meet you Mike, You have a nice green shirt!`. Without
  perception: an LLM answer ("I have no current visual observations ..."). The user confirmed it works.

Before this rule, in `conversations.jsonl`, "Hello, my name is mike" → "Hello Mike, I see one person, wearing a gray
shirt, ..." (free text).

### 8.2 Response time (report `d4527d9`)

- Example: "how was your day" → 4637 ms, prompt 501 tokens, answer 44 tokens.
- Direct `/api/chat` with ~670 prompt tokens / 44 answer tokens:
  - prompt 1.0 s (cold) / 0.10–0.13 s (prefix cached);
  - answer 4.2–4.3 s at **~10.3 tokens/s**;
  - total 4.4–5.3 s.
- Cause: 42 GB of weights are read per token. Memory bandwidth ~960 GB/s gives ≤ ~20 tokens/s, and Isaac Sim shares
  the GPU (62–71 % busy).
- `num_ctx` 4096 → 3072 gave 9.4 → 10.4 tokens/s only.
- Options, none applied:
  - one-sentence answers (~1.5–2 s);
  - `llama3.1:8b` (<1 s, weaker);
  - `--max-fps 60` (not measured).

---

## 9. Gestures demo (`g2-gestures/demo_gestures.sh --hand right`)

### 9.1 Isaac Sim closed immediately (commit `12c59b5`)

```
[g2-gestures] loading the asset failed: UnboundLocalError("cannot access local variable 'omni' where it is not associated with a value")
[11.554s] Simulation App Shutting Down
```
- **Cause:** `gestures_core/isaac_rig.py: import_urdf()` used `omni.kit.app...` on its first line but had
  `import omni.kit.commands` later in the same function, which makes `omni` local to the whole function.
- **Fix:** the import moved to module level.
- An AST scan of both projects found no other "name used before a local import" case.

### 9.2 `--gesture X` never played (commit `12c59b5`)

- **Cause:** `gesture_app.py` main loop: `if state.pop("start_gesture") and now - t_start > 1.0` popped the gesture on
  frame 1, while the time check was still false.
- **Fix:** check the time first.
- **Test (headless):** fist played; e.g. `R_index_mcp_joint commanded +1.250 measured +1.257`; `gestures.jsonl` 35
  lines.
- 44 g2-gestures tests pass (`/workspace/g2sc/.venv-sim/bin/python -m pytest -q tests` in `/workspace/g2gestures`).

The user then saw the UI window and the joint values move:
- `arm_*` gestures fail in hand mode: `no arm joints of model g2_arm in the loaded asset`. Expected: use
  `--mode robot`.

### 9.3 Viewport shows no hand (IN PROGRESS, uncommitted)

Agent screenshots via `gesture_cli.py screenshot` (`capture_viewport_to_file`):

| Step | Screenshot | Change |
|---|---|---|
| User's run, original code | **all black** | — |
| + `add_default_lights()` (dome 1000 + distant 2500) + camera on the bbox of the hand prim | **uniform light grey** (dome background only, no hand) | lights now work |
| + camera near clip 0.01 m | **not tested** (run interrupted by the user) | — |

Camera diagnostics logged by the new code (hand mode):
```
camera: {'target': '/omnihand_pro_right/root_joint', 'bbox_prim': '/omnihand_pro_right',
 'bbox_min': [-0.033, -0.049, -0.003], 'bbox_max': [0.143, 0.103, 0.221],
 'eye': [0.505, 0.027, 0.159], 'look_at': [0.055, 0.027, 0.109], 'viewport_camera': '/World/G2G_CloseCam'}
```
- The aim is right: the camera looks along −X from 0.45 m at the hand's centre.
- Leading hypothesis: `UsdGeom.Camera.Define` default `clippingRange` is (1, 1000000) and the stage is in metres, so the
  near plane at 1 m clips the hand 0.45 m away. Fix written:
  `cam.CreateClippingRangeAttr(Gf.Vec2f(0.01, 1000.0))`.
- Also checked: all 28 mesh files referenced by the resolved URDF exist; the URDF has 21 `<visual>` elements.

How to continue:
1. **Free GPU memory first.** A second Isaac Sim next to Llama (42 GB) + another sim crashed with
   `CUDA error 700 illegal memory access`. Use `ollama stop llama3.3:70b` or close the other sim.
2. Copy the code: `rsync -a --exclude outputs --exclude gestures/custom ~/Agibot-G2/g2-gestures/ ~/geniesim_workspace/genie_sim/g2gestures/`.
3. Run headless on a free UDP port. Use the numpy fix: `omni_python` with `LD_LIBRARY_PATH` containing the folder of
   `libgfortran-040039e1.so*`; plain `/isaac-sim/python.sh` fails with `ImportError: Error importing numpy`.
   ```bash
   docker exec -u 1000 -e HOME=/home/isaac-sim -w /workspace/g2gestures geniesim3 bash -lc \
     "LIB=\$(find /isaac-sim /usr/local/lib /usr/lib -name 'libgfortran-040039e1.so*' | head -1); \
      export LD_LIBRARY_PATH=\$(dirname \$LIB):\$LD_LIBRARY_PATH; \
      omni_python gesture_app.py --mode hand --hand right \
      --asset outputs/run_20261214_141632/omnihand_pro_right_resolved.urdf \
      --out outputs/viewtest --kit-dir /workspace/.kit --headless --exit-after 120 --port 47121"
   # after the log shows "[g2-gestures] running", in another shell:
   docker exec -u 1000 -e G2G_PORT=47121 -w /workspace/g2gestures geniesim3 python3 gesture_cli.py screenshot
   ```
4. Look at the PNG under `~/geniesim_workspace/genie_sim/g2gestures/outputs/viewtest/`.
5. If the hand is still invisible, other suspects:
   - headless capture not rendering the stage geometry (compare with the GUI);
   - URDF visual meshes imported as instanceable / with a purpose that is not rendered;
   - the default grey material blending into the grey dome background (lower the dome intensity or add a ground plane).
6. Then: remove or keep the `camera:` debug log line, run the 44 tests, commit, and let the user check the GUI window.
7. Robot mode (`--mode robot`) uses the same `close_up_camera`/lights path (distance 2.6 m); verify it too.

---

## 10. Git / push

- `git push origin main` fails: `could not read Username for 'https://github.com'`. No credential helper, no SSH key
  check was allowed.
- The user tried in a terminal tab, then decided to push later themselves.
- To push: `cd ~/Agibot-G2 && git push origin main`. The username is the GitHub user; the password is a personal
  access token:
  - classic token: `repo` scope;
  - fine-grained token: Contents read/write on `Agibot-G2`.
- **Revoke the token pasted in the chat on 2026-12-14.**
- Unpushed commits made in this session (on top of the fast-forwarded feature branch, `6833ba7`):

| Commit | Summary |
|---|---|
| `ce5228d` | Lab launch: restart a stopped geniesim3 container; gestures demo starts the container itself |
| `fcd4f4a` | YOLO node: camera watchdog re-subscribes when frames stop; log the real YOLO device |
| `7d1df5e` | Sim: keep the head camera where it is dragged in the viewport (manual/static mode) |
| `aaeaf0f` | Report: lab PC launch fixes |
| `85ad187` | LLM: lab PC uses llama3.3:70b from the host Ollama service; 120 s timeout |
| `2d06777` | Report: lab PC progress with Ollama |
| `6bcb5e1` | LLM: fixed greeting from YOLO; num_ctx 3072 |
| `07449e3` | YOLO node restarts itself when camera frames do not come back; optional sim fps limit |
| `8d99b90` | Report: greeting rule, Ollama GPU check, YOLO self-restart |
| `d4527d9` | Report: Llama response time |
| `12c59b5` | g2-gestures: fix hand not loading (UnboundLocalError 'omni') and --gesture never playing |
| (next) | this handoff report |

---

## 11. Pitfalls on this machine (read before acting)

1. **GPU memory is the bottleneck.**
   - Llama 70B takes ~41.7 GB; Isaac Sim ~3.5 GB; YOLO ~0.5 GB.
   - A second Isaac Sim instance next to these crashed with `CUDA error 700` (test instance only; the user's sim
     survived).
   - Check `nvidia-smi` before starting anything. `ollama stop llama3.3:70b` frees 42 GB; the reload takes ~76 s.
2. **Never stop the user's processes.** Their demo or gestures app may be running in the container. Use separate UDP
   ports (camera 47110 → test 47198/47199; gestures 47120 → test 47121) and separate ROS topics for tests (`--topic`,
   remaps `-r /shirt_color/...:=/tN/...`).
3. **The launchers use `docker exec -it`**, so without a TTY they print "the input device is not a TTY". Run the inner
   commands with `docker exec` without `-t`. The host launchers also copy the code into `/workspace/...` first; tests
   inside the container run on the copy, so re-copy after edits (`g2-shirt-color/sim/copy_to_container.sh`, or rsync
   for gestures).
4. **Isaac Sim python needs the libgfortran `LD_LIBRARY_PATH` fix** (`sim/omni_run.sh` / `demo_gestures.sh`) or numpy
   fails to import.
5. ROS 2 commands must run **inside the container** (Jazzy). The host's Humble cannot see the topics.
6. `ros2_node.py` parameters: float params need floats in `--ros-args` (`stall_resubscribe_s:=0.0`, not `0`).
7. No `gh`, no GitHub credentials, no git identity. Do not try to push; leave it to the user.
8. Kit warnings `Failed to create directory /isaac-sim/kit/data/documents/...` and `extension.toml doesn't exist` are
   harmless noise.
9. `outputs/` folders are not in git; logs for runs live in `~/geniesim_workspace/genie_sim/g2sc/outputs/` and
   `.../g2gestures/outputs/`.

## 12. Useful commands

```bash
# demos (host)
cd ~/Agibot-G2 && bash g2-shirt-color/sim/demo_full.sh                                # Isaac Sim + YOLO + Llama
cd ~/Agibot-G2 && bash g2-shirt-color/sim/demo_full.sh --no-llm
cd ~/Agibot-G2 && bash g2-shirt-color/sim/demo_full.sh --scene extended --camera virtual --camera-mode manual
cd ~/Agibot-G2 && bash g2-gestures/demo_gestures.sh --hand right                      # --mode robot for arm gestures
# container shell
cd ~/geniesim_workspace/genie_sim && geniesim docker5.1 into
ros2 topic echo /llm/response
ros2 topic pub --once /shirt_color/utterance std_msgs/msg/String "{data: 'Hello, my name is Anna'}"
cd /workspace/g2gestures && python3 gesture_cli.py play fist        # gestures UDP (G2G_PORT for other ports)
# tests (container)
docker exec -u 1000 -e HOME=/home/isaac-sim -w /workspace/g2sc geniesim3 bash -lc '.venv-sim/bin/python -m pytest -q tests'          # 137 passed
docker exec -u 1000 -e HOME=/home/isaac-sim -w /workspace/g2gestures geniesim3 bash -lc '/workspace/g2sc/.venv-sim/bin/python -m pytest -q tests'  # 44 passed
# Llama
ollama list; ollama ps; ollama stop llama3.3:70b
# debugging a stuck Python process in the container
docker exec -u 0 geniesim3 /opt/pyspy/bin/py-spy dump --locals --pid <PID>
```
