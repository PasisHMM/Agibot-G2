# 2026-12-14 – Isaac Sim + YOLO + local Llama integration

Branch: `feature/isaac-sim-llama-integration` (from `main` at `da2f795`). Not merged into `main`.
Lab tutorial for 2026-12-15: [`docs/ISAAC_SIM_LLAMA_LAB_TUTORIAL.md`](../ISAAC_SIM_LLAMA_LAB_TUTORIAL.md).

**Honest status:** everything was developed and tested on the Windows development laptop. It has no Isaac Sim
renderer, no ROS 2, no Ollama and no lab GPU. **Isaac Sim, the character animation, camera control inside Isaac Sim,
ROS 2 topics, real Llama answers, GPU inference and the full `demo_full.sh` run have NOT been executed.** They are
the lab-day test list (section 9). The physical robot and the AGIBOT GDK were not touched, as instructed.

## 1. Architecture

```text
Isaac Sim (spawn_people_publish.py, omni_python)
  scene JSON -> people, lighting, idle animation attempt, camera (virtual | mounted | robot prim)
  camera control: UDP 127.0.0.1:47110 (sim/camctl.py)  <- camera_teleop.py, dashboard, sim/camera_bridge.py (/g2sc/camera/cmd)
  writes sim/ground_truth.json, sim/camera_state.jsonl (evaluation only)
  | /genie_sim/head_front_camera_rgb (rgb8, 640x400, ROS 2 render-product writer, as before)
ros2_node.py (YOLO-pose + torso + color, existing node, extended)
  | /shirt_color/result  (old keys + "perception": schema 1.0)     | /shirt_color/annotated
llm_bridge.py (Ollama llama3.2:3b, async, bounded queue, template fallback)    dashboard.py (localhost:8080)
  <- /shirt_color/utterance, /llm/query      -> /llm/response, /llm/status
```

YOLO does the perception; Llama gets only structured observations (no images). The LLM bridge has no Isaac Sim
dependency and can later sit on top of the physical-robot perception unchanged (same `/shirt_color/result`).

## 2. Files

Modified:

| File | Change |
|---|---|
| `g2_shirt_color/color.py` | chroma rule, V-percentile trim, hue-edge merge, `color_confidence`, `unknown` |
| `g2_shirt_color/torso.py` | implausible-hip check, `arm_mask()` for forearms crossing the torso |
| `g2_shirt_color/pipeline.py` | arm masking, unknown not voted in smoothing, `vote_share`, `device_info()`, compact keys |
| `g2_shirt_color/annotate.py` | configurable overlay: track id, detection/color confidence, distance, TARGET |
| `g2_shirt_color/dialogue.py` | sentence for `unknown` |
| `configs/default.yaml` | new `color`, `torso`, `annotate`, `perception` keys |
| `ros2_node.py` | perception schema in result, perception/metrics/raw-frame logging, storage limit, `device`, `respond_to_utterance`, full tracebacks |
| `sim/spawn_people_publish.py` | `--scene`, `--lighting`, `--animation`, `--camera mounted`, robot inspection, camera controller + UDP, `--sim-keys`, camera_state.jsonl, ground truth |
| `sim/lab_start.sh` | `--demo full` |
| `docs/ISAAC_SIM.md`, `README.md` | pointers |

New: `g2_shirt_color/perception.py`, `g2_shirt_color/llm.py`, `configs/llm.yaml`, `configs/scenes/{basic,extended,group,distance_eval}.json`,
`llm_bridge.py`, `dashboard.py`, `camera_teleop.py`, `sim/camctl.py`, `sim/scenes.py`, `sim/camera_bridge.py`,
`sim/demo_full.sh`, `sim/export_run.sh`, `scripts/evaluate_sim.py`, `scripts/collect_env.py`,
`docs/ISAAC_SIM_LLAMA_LAB_TUTORIAL.md`, tests `test_color_robust.py`, `test_torso_arms.py`, `test_perception.py`,
`test_llm.py`, `test_camctl_scenes.py`, `test_dashboard_eval_scripts.py`.

## 3. Decisions

- **Reuse, not rewrite.** The existing node, topic, sim script and `lab_start.sh` were extended. `demo_around.sh` and
  the physical-robot app (`g2_app.py`, `g2_adapter.py`) are unchanged in behavior, apart from the shared color changes.
- **Backward-compatible schema.** `/shirt_color/result` keeps every old key and gets `perception` (schema 1.0).
  `distance_m` is null unless a depth sensor measured it. Ground truth is written only to evaluation files.
- **Camera control over UDP, not rclpy in omni_python.** Whether Isaac Sim 5.1's Python can import rclpy was not
  verifiable here. A localhost UDP socket is standard library, and the container uses host networking. ROS 2 control
  is a separate small node (`sim/camera_bridge.py`).
- **Keyboard in a separate terminal** (`camera_teleop.py`). Space, W/E/R etc. are Isaac Sim / Kit shortcuts, so
  in-window keys are optional (`--sim-keys`, arrows/Home/End only).
- **Virtual vs. attached camera made explicit:** `virtual` = independent virtual camera (not a G2 joint model);
  `mounted` = child of a robot link (turning = the whole robot model turns); `robot` = USD camera prim. The real mount
  point was **not** inspected (no robot USD on the laptop); the sim now logs all camera prims and head links so it
  can be chosen at the lab.
- **Animation:** `--animation auto` references `Isaac/People/Characters/Biped_Setup.usd`, finds its `AnimationGraph`
  prim and runs `ApplyAnimationGraphAPICommand` on each character `SkelRoot` (the mechanism used by Isaac Sim's
  people tools; idle is the graph's default state). This is from memory of the Isaac Sim people tooling, **not checked
  against the 5.1 docs or installed files**. Every step is logged; on failure the sim says `DEGRADED MODE ... T-pose`.
  No manual joint rotation was implemented. YOLO keypoints give an objective check (`arm_pose`).
- **Scenes as JSON** (Isaac Sim's Python may not have PyYAML). Extended/group scenes reuse the 3 character assets
  known to load on 5.1; others can be set per person (`asset`).
- **Ollama via HTTP standard library**: no new Python dependencies at all. Model ids `llama3.2:3b` (2.0 GB) and
  `llama3.1:8b` (4.9 GB) and the `/api/chat`, `/api/tags`, `/api/ps` shapes were checked on ollama.com / the Ollama API doc today.
- **One responder:** with Llama enabled the node does not answer utterances (`respond_to_utterance:=false`); with
  `--no-llm` the old template answers.
- **Startup safety:** `demo_full.sh` never deletes environments, does no destructive Docker operation, stops only its
  own PIDs (leftovers only if their cwd is this project folder), bounded waits, prints the last 40–60 log lines instead
  of a grep filter, restarts YOLO / Llama / dashboard / camera bridge up to 3 times.

## 4. Color pipeline changes (Task C)

| Weakness found | Change | Config |
|---|---|---|
| Dull / dark pixels get a random hue (gray read as brown/orange) | low chroma `s*v/255 < 15` → achromatic | `chroma_min` |
| Shadows and highlights shift the vote | drop darkest/brightest 5 % by V (equal values kept) | `trim_v_percent` |
| One color split by a hue bin edge → "pattern" | adjacent classes merged by circular mean hue | `merge_adjacent` |
| Always a color, even from 20 pixels | `color_confidence` heuristic + `unknown` | `unknown_conf`, `unknown_min_pixels`, `dominance_margin` |
| Forearms / hands across the chest counted as shirt | mask elbow–wrist segments whose midpoint is inside the torso | `torso.exclude_arms`, `arm_width_ratio` |
| Bad pose: hips at shoulder height | treat hips as missing (box-based torso) | `torso.min_hip_drop_ratio` |
| Unknown frames could flip smoothed color | unknown frames do not vote | – |

RGB/BGR was checked along all paths: Isaac `rgb8` → `ros_image.image_to_bgr`; GDK JPEG/RGB → `g2_adapter` (unchanged,
tested); offline `cv2.imread` (BGR). The color module documents that it takes BGR. YOLO was **not retrained**.

Real-image check (yolov8n-pose, CPU laptop): `eval_accuracy.py` on the 2 labeled samples gives 50 % before and after
(bus.jpg beige ✓, zidane.jpg dark blue → black ✗). The first version of arm masking flipped bus.jpg to brown (beige 0.49
vs brown 0.49, a near tie); masking was then limited to arms crossing the torso, and beige came back with
`color_confidence` 0.33. On 6 own photos all answers are unchanged ("black"). **There is no measured accuracy gain on
real data**: the evidence for the changes is the synthetic unit tests. The sim evaluation (S10) is the planned measurement.

## 5. Dependencies and configuration

No new Python packages (Ollama client = `urllib`; dashboard = `http.server`). New external, optional: Ollama on the host
plus the `llama3.2:3b` model. New config files: `configs/llm.yaml`, `configs/scenes/*.json`. New default keys in
`configs/default.yaml` (all optional). Ports: dashboard 8080 (localhost), camera control UDP 47110 (localhost).

## 6. Automated tests

`pytest` (laptop, Python venv, ultralytics with the real yolov8n-pose weights for the smoke test):

| Run | Result |
|---|---|
| Before changes (`main`) | 54 passed |
| After changes | **112 passed**, 0 skipped |

New tests (all **mock / offline** unless noted): color robustness (unknown, confidence, chroma, trimming, hue merge,
black/white/gray, shadowed red), torso (hip check, arm mask, arm excluded from color), perception schema (null distance,
nulls for skipped people, bearing, arm pose, stale, memory), LLM (config, context current/stale/none, closest-with-depth,
speaker ambiguity, message separation of rules/data/user, mock agent and history, backend failure → grounded fallback,
sanitize, bounded async queue, **fake Ollama HTTP server** protocol, unreachable host), camera controller (commands,
manual steps, tilt limits, reset, rotation, spin/pause, sweep timing and event, look-at, field-of-view ground truth,
UDP round trip), scenes (four files valid, basic/extended exactly as specified, group all in view, distance_eval
balanced, validation errors), dashboard (state, HTTP endpoints), offline evaluation (matching, skipping moving camera,
confusion matrix), `bash -n` on all `sim/*.sh` and `lab_g2/g2_demo.sh`, `demo_full.sh` argument handling.

Also run by hand: `llm_bridge.py --backend mock --ask ... --perception <file>` (works); `llm_bridge.py --check` against
a closed port (clear error, exit 1); dashboard page with a test harness (real YOLO frame, no ROS) in a browser: stream,
people table, camera button (mode → manual, yaw 5°), question → conversation all work.

## 7. Verified in this environment / needs the lab

| Feature | Laptop | Lab |
|---|---|---|
| Color / torso / perception / LLM context logic | unit tests | – |
| YOLO on real photos | yes (CPU) | GPU speed |
| Llama protocol | fake server only | **real Ollama + llama3.2:3b answers, latency, VRAM** |
| Dashboard | page + API with harness | with ROS 2 topics |
| Camera controller | unit tests + UDP | **inside Isaac Sim (image turns / tilts)** |
| Scenes, lighting presets | JSON validation | **render, collisions, visibility** |
| Idle animation | not run | **does the graph attach? arms down?** |
| Mounted / robot camera | not run | **mount link exists, pose sensible** |
| `demo_full.sh` | syntax + args | **full run, timeouts, watchdog, cleanup, evaluation** |
| GPU / CUDA | not available | `environment.json`, `YOLO device`, `/api/ps` |

## 8. Known limitations and open points

- Animation API usage unverified (see 3). If it fails, T-pose remains (documented degraded mode).
- `--camera mounted` assumes `/genie/head_link3` (from the earlier camera prim path) and an offset of 0.1 m; the right
  link/offset must be read from the inspection output. A link that is an instance proxy cannot get a child camera →
  automatic fallback to the virtual camera with a log line.
- Any camera motion (and now also static mode with control enabled, which is the default) unloads the robot's physics
  payload so the model can turn — same mechanism as the existing sweep. Pass `--control-port 0` to keep the old static
  behavior.
- Distance: no depth is connected in `demo_full.sh` (the sim's `--depth` option exists, the node supports
  `depth_topic`, but it is untested). Llama is told that distance is unavailable.
- Evaluation matches people by bearing (±10°) and uses only frames with a non-moving camera; occlusion is not modeled.
- The watchdog restarts a component with its command line re-split by the shell (paths with spaces would break; the
  run folder is relative, so this is not hit in practice).
- `--sim-keys` and the no-sudo Ollama install line are not verified.
- The handoff document's GDK / P6.1 issue is unrelated and was not touched.

## 9. Commands for the lab day

```bash
cd ~/Agibot-G2 && git fetch origin && git checkout feature/isaac-sim-llama-integration && git pull --ff-only
bash g2-shirt-color/sim/demo_full.sh --check
OLLAMA_HOST=127.0.0.1:11434 ollama serve &     # HOST, if Ollama is not already running
ollama pull llama3.2:3b
bash g2-shirt-color/sim/demo_full.sh --scene basic          # dashboard http://127.0.0.1:8080
bash g2-shirt-color/sim/demo_full.sh --scene extended --minutes 6
bash g2-shirt-color/sim/demo_full.sh --scene group --minutes 3
bash g2-shirt-color/sim/demo_full.sh --scene distance_eval --minutes 6 [--lighting dim]
bash g2-shirt-color/sim/export_run.sh
```

Fallbacks: `--no-llm`; `--llm-cpu`; `--yolo-device cpu`; `--animation none`; `--no-dashboard` (rqt_image_view);
`bash g2-shirt-color/sim/lab_start.sh` (old demo); offline PNGs (tutorial S4).

Prioritized checklist:

1. S0 `--check`: GPU, torch CUDA, Ollama reachable, model present.
2. `--scene basic --no-llm`: camera topic rate, perception, annotated view (P0 baseline). Record a run.
3. Check `sim.log` animation line and the dashboard **arms** column; if degraded, rerun with `--animation none` and move on.
4. Camera: `camera_teleop.py` left/right/up/down/reset, `mode spin`, `look 1`.
5. Llama: `llm_bridge.py --check`, then the S9 questions in the dashboard; watch `nvidia-smi`.
6. Evaluation runs (extended, group, distance_eval, one lighting variant); export every run immediately.
7. Optional: `--camera mounted` after reading the robot links from `sim/scene_inventory.json`.

## 10. Git

Commits on `feature/isaac-sim-llama-integration` (from `da2f795`):

- `8fb2a4a` Perception: color confidence, explicit unknown, trimming, arm masking, perception schema 1.0
- `b5de3b1` Local Llama bridge and live dashboard
- `931b189` Sim: scene configs, idle animation attempt, camera control, one-command full demo, evaluation
- `ceacace` Docs: lab tutorial, report, pointers
- a final commit with this push/review section

No weights, outputs, secrets or virtual environments are committed (`outputs/`, `models/*.pt`, `.venv*` are ignored;
the diff was scanned for model/archive/image files and key/password/token strings before pushing).

## 11. Push / review

- Pushed `feature/isaac-sim-llama-integration` to `origin` on 2026-12-14 (new branch; `main` untouched, nothing merged).
- No pull request was opened. Open one for review at
  https://github.com/PasisHMM/Agibot-G2/pull/new/feature/isaac-sim-llama-integration
  or test directly on the lab PC with `git checkout feature/isaac-sim-llama-integration`.
- Merge into `main` only after the lab run confirms the P0 baseline (checklist items 1–2).
