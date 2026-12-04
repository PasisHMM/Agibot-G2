# G2 Shirt Color — decisions and implementation plan

Status: **All four phases are implemented.** Phases 1–2 are tested on the laptop. Phases 3 (Isaac Sim)
and 4 (robot) are partly tested and need the lab computer and the real G2.
Sections: phase 1 → 5, phase 2 → 6, phases 3–4 → 7, **what you need to do next → 8**.

## 1. Decisions (grill-me interview, 2026-11-29)

| # | Topic | Decision |
|---|-------|----------|
| Q1 | Priority | Simulation must work end-to-end first. Order: (1) core + images/webcam, (2) ROS 2 node, (3) Isaac Sim, (4) real robot. |
| Q2 | Sim platform | Lab VM (RTX 6000), existing `geniesim3` image (Isaac Sim 5.1). `geniesim4` (Isaac Sim 6.2) only if 5.1 blocks us. |
| Q3 | People in sim | Isaac Sim human characters with recolored shirt material first, time-boxed to 2 working days; fallback = billboard with a real person photo (or textured mannequin). Sim proves integration; color accuracy is proven on real images. |
| Q4 | Camera / distance | Head color camera (`kHeadColor`, 640x400) only; depth optional for a distance cut-off (default 3.5 m). People 1–3 m, mostly facing the robot. Sim characters at 1, 2, 3 m. |
| Q5 | Trigger | Single entry point "analyze now, optional name", used by: ROS 2 topic in sim, typed input on webcam, our on-robot dialogue handler, and (if feasible) a LinkSoul skill. |
| Q6 | Several people | Spoken answer for the closest person facing the robot (nose + both eyes visible); else the closest; no torso → "Nice to meet you, X! Please step a little closer so I can see you." JSON/image always list everyone. |
| Q7 | Network | Internet allowed (cloud OK). Detection/color still run fully offline. |
| Q8 | Colors | 13 base names (black, gray, white, red, orange, yellow, green, cyan, blue, purple, pink, brown, beige) + dark/light prefix (not for black/white/gray). < 35 % dominant share → "patterned … with A and B". Report visible outer layer. Gray-world white balance on. "I'm not quite sure, but …" below a confidence threshold. |
| Q9 | Demo display | Robot: speech + own browser page (MJPEG, port 5001, does not clash with grasp demo's 5000) + JSON log. Sim: `rqt_image_view`, terminal, saved PNGs. Webcam: OpenCV window with FPS and stage timings. |
| Q10 | Speed | On trigger: 5-frame burst, vote; answer starts ≤ 2 s after the name. Continuous: ≥ 10 FPS at 640 px on laptop/sim; robot every 3rd frame, smoothing over last 10 per track. Default `yolov8n-pose` @ 640; `s` and 320/480 via YAML. |
| Q11 | Laptop | Phase 1: native Windows Python 3.12 venv (CUDA torch, RTX 4060, webcam). Phase 2: WSL2 Ubuntu 24.04 + ROS 2 Jazzy with a replay publisher (image folder / recording → `sensor_msgs/Image`). No Isaac Sim on the laptop. `ultralytics==8.4.145` (same as grasp demo). |
| Q12 | Voice path | Main: on-robot GDK — call mode + `get_asr_text()` → parse "my name is X / I'm X / I am X" → analyze → `play_tts()`. Backup: LinkSoul AgentSDK. |
| Q13 | Speech failure | Robot has never spoken so far. Run a speech diagnostic first; if speech fails, fallback is **text only** for now (browser page, terminal, JSON). |
| Q14 | Robot access | Team is fixing robot access separately. Phase 4 begins with a read-only check script; nothing is installed on the robot without approval. |
| Q15 | Repo | Local `D:\unic\Semester 6\Smart Factory\Agibot G2`, remote `https://github.com/PasisHMM/Agibot-G2` (`main`). Local commits only; push only on request. |
| Q16 | Layout | Everything under `g2-shirt-color/`; repo root gets a short pointer README. |
| Q17 | Accuracy test | Photos in `g2-shirt-color/data/eval/` (git-ignored, privacy). `labels.csv`: `filename,upper_color,lighting,notes` (lighting ∈ lab/daylight/indoor; label = closest person). Scores: base-color accuracy, stricter prefix accuracy, confusion table, per-stage timings, per-lighting breakdown. Saved G2 head-camera frames go in the same set. |

## 2. Facts found (sources cited)

- **Grasp demo** (github.com/superb-b/G2-robot-grasp-demo): YOLO runs **on the robot** (aarch64 venv, `torch==2.14.0`, CUDA 13 wheels, `ultralytics==8.4.145`). Setup screen must show `thor` → strongly suggests NVIDIA Jetson Thor (T5000); **not confirmed**, check script will verify. Frames: `gdk.Camera().get_latest_image(gdk.CameraType.kHeadColor, 500.0)` → JPEG bytes → `cv2.imdecode`; depth `kHeadDepth` → uint16 mm, not time-synced with color. Head RGB 640x400, fx≈304.3, cx≈321, cy≈199.3. Web panel on port 5000. SSH `agi@10.42.1.101`; env via `~/app/env.sh` and `~/app/gdk/scripts/env.sh`.
- **G2 Python API** (robotfaq.vercel.app/docs/G2-python-api): `Interaction()` has `set_language`, `set_volume`, `set_wakeup_switch`, `set_audio_switch`, `set_call_mode`, `play_tts`, `play_audio`, `get_func_status`, `get_asr_text`, `register_callback(...)` (signature undocumented → read with `help()` on the robot). Display: only `set_display_switch`, `play_video`.
- **Wake word** "Hi Genie" is built in (G2 user manual, agibot.com/filepage/296.html). Built-in LLM assistant recommends "a stable network"; offline ASR not confirmed.
- **Genie Sim** v3.6.0: `geniesim3` is marked E.O.L. (default now `geniesim4`, Isaac Sim 6.2). RT scene `scene_pnp_g2_op.yaml` configures `/genie_sim/head_front_camera_rgb` + `_depth` (640x400, 10 Hz) via `scenes/GDK/demo.usda` (not in repo, from assets) — contradicts the observed "no camera topics"; to investigate in phase 3. Benchmark: camera publishing exists in `app/ros_publisher/camera.py` (OmniGraph `ROS2CameraHelper`, namespace `genie_sim`) gated by `app.enable_ros` (false in g2op configs); preview PNGs are written in `corobotpolicy.py`. Head camera prim `/genie/head_link3/head_front_Camera`. Extra scene objects are rigid USD props; **no confirmed support for human characters** — we reference USDs ourselves. No audio/ASR/TTS simulation.
- **Isaac Sim 5.1 people**: assets under `Isaac/People/Characters`; `omni.anim.people` announced as deprecated; material recoloring **not documented** (USD material rebinding expected to work, unverified).
- **LinkSoul AgentSDK** (github.com/AgibotTech/agibot_agentsdk_sample_code): cloud-only (`wss://open.agibot.com/...`), needs App ID/Key/Secret, region must match, documented to run on a PC (not confirmed on robot), G2 support not confirmed. Detailed guide to be moved to `docs/LINKSOUL.md` (draft exists in session scratchpad).

## 3. Implementation plan

Each phase ends with a stop: results + timings in this report, wait for OK.

**Phase 1 — Core + images/webcam (laptop, Windows)**
1. Scaffold `g2-shirt-color/`: `pyproject.toml`, pinned `requirements.txt`, `.gitignore` (models, `data/eval/`, outputs), `configs/default.yaml`, root pointer README, README with AGPL-3.0 note.
2. `scripts/download_models.py`: downloads `yolov8n-pose.pt` / `yolov8s-pose.pt` once, verifies pinned SHA-256; runtime loads only local files.
3. TDD core (no ROS/Isaac/robot imports):
   - `torso.py`: keypoint → shrunken quadrilateral; fallbacks (hips missing → box bottom / fixed ratio; shoulders missing → reason "no torso visible").
   - `color.py`: white balance, skin/shadow masks, HSV naming with configurable bins, dark/light prefix, dominant share, second color, pattern rule, confidence → "not sure".
   - `select.py`: closest-facing person choice.
   - `smoothing.py`: per-track majority vote; burst voting.
   - `sentence.py`: result + optional name → sentence (normal / pattern / not sure / step closer).
   - `pipeline.py`: `ShirtColorYOLO(cfg)(frame, depth=None, name=None) -> Result`; depth cut-off; per-stage timings.
   - `annotate.py`: box, keypoints, torso polygon, label, swatch.
   - pytest with synthetic images (solid, stripes, gray/white/black, dark lighting, warm cast).
4. Adapters `run_images.py` (→ annotated images + results.json/CSV) and `run_webcam.py` (overlay, FPS, timings, typed "my name is X" trigger).
5. `eval_accuracy.py` + run on your labeled photos (when provided).
6. `docs/SETUP_LAPTOP.md` (Windows part).

**Phase 2 — ROS 2 node (laptop; as built: Docker image `g2sc-ros:jazzy`, not WSL2 — optional for the lab, see section 7)**
- `ros2_node.py`: params for image/depth topics; publishes JSON (`std_msgs/String`) + annotated image; continuous mode + on-demand via `/shirt_color/utterance` (String) and a trigger service; sentence topic.
- `replay_publisher.py` for tests; Docker part of `SETUP_LAPTOP.md`.

**Phase 3 — Isaac Sim (lab computer — a physical Linux PC, not a VM; geniesim3)**
- Investigate the head-camera stream: RT scene camera config vs benchmark `app.enable_ros`; pick simplest working path, document what is confirmed.
- Place 2–3 characters at 1/2/3 m with recolored shirts (2-day time-box) → else billboard fallback.
- `sim/run_sim.sh` (host vs container commands marked), saves annotated frames; `docs/ISAAC_SIM.md`. AgiBot code untouched.

**Phase 4 — Real robot**
- `robot/check_robot.py` (read-only): board, OS, Python, torch/CUDA/Ultralytics, disk, RAM, GDK import, camera frame, `help(Interaction)` dump, speech diagnostic (`get_func_status`, audio switch, volume, `play_audio`, `play_tts`).
- `g2_adapter.py` (GDK camera), `g2_dialogue.py` (call mode + ASR → trigger → TTS, text-only fallback), browser page on port 5001.
- Jetson → CUDA (optional TensorRT export); CPU/ONNX path documented if board differs.
- Separate venv + offline wheelhouse install script + systemd user service; grasp demo untouched. `docs/ROBOT_DEPLOY.md`, `docs/LINKSOUL.md`.

## 4. Open items / risks (non-blocking)

- Board identity unconfirmed (Thor likely).
- Robot speech has never worked; GDK ASR semantics undocumented; built-in assistant may answer in parallel.
- Light scene camera topics: config says yes, observation says no.
- Isaac Sim character recoloring and YOLO-pose keypoint quality on synthetic humans unverified.
- `geniesim3` is end-of-life.
- LinkSoul: G2 support, region and on-robot execution unconfirmed.
- Labeled photo set still to be provided.

## 5. Phase 1 results (2026-11-29)

### What was built
| File | Purpose |
|---|---|
| `g2_shirt_color/pipeline.py` | `ShirtColorYOLO(cfg)(frame, depth=None, name=None, track=False)`, `analyze_burst(frames, name=)`, depth cut-off, per-stage timings, offline enforcement |
| `g2_shirt_color/torso.py` | Shoulder/hip quadrilateral, bilinear shrink (18 % sides, 12 % top, 8 % bottom), hips-missing fallback (1.4 × shoulder width, capped by box), skip reasons |
| `g2_shirt_color/color.py` | Per-pixel HSV naming (13 names), brown/beige/pink rules, dark/light prefix from medians, pattern rule (< 35 %), "sure" (≥ 50 % and ≥ 150 px), gray-world white balance from background pixels, optional skin/shadow masks |
| `g2_shirt_color/selection.py`, `smoothing.py`, `dialogue.py`, `annotate.py`, `config.py` | Target choice, track/burst voting, name parsing + sentence, overlay, YAML config |
| `configs/default.yaml` | All thresholds and hue borders |
| `run_images.py`, `run_webcam.py`, `eval_accuracy.py`, `scripts/download_models.py` | Adapters a/b, accuracy test, pinned-hash download |
| `tests/` (47 tests) | Synthetic solid colors, prefixes, dark lighting, stripes, 3-color pattern, warm-light white balance, torso geometry/fallbacks, selection, smoothing, sentences, pipeline without model, model smoke test |
| `README.md`, `docs/SETUP_LAPTOP.md`, `docs/LINKSOUL.md`, root `README.md` pointer | Docs |

### Environment (laptop)
Windows 11, RTX 4060 Laptop (8 GB, driver 617.42). Only Python 3.14 was installed, so a uv-managed
**Python 3.12.15** venv was created (`g2-shirt-color/.venv`, git-ignored). torch 2.14.0+cu130 (CUDA OK),
ultralytics 8.4.145, opencv-python 5.0.0.93, numpy 2.5.3, lap 0.5.14. Full freeze: `requirements-lock-win.txt`.
Model hashes pinned from the files downloaded on 2026-11-29 from `ultralytics/assets` release `v8.4.0`
(trust-on-first-download; no official published hash was found).

### Validation
- `pytest`: **47 passed** (incl. model smoke test on Ultralytics' `bus.jpg`).
- Sample images (Ultralytics `bus.jpg`, `zidane.jpg`), annotated output in `outputs/images_640/` (git-ignored):
  - bus.jpg: person 1 (target) **beige** coat (51 %, second brown) ✔; person 3 **black** jacket (81 %) ✔;
    person 2 at the image edge skipped "no torso visible" ✔.
  - zidane.jpg: both men **black** (64 % / 70 %) — dark suits, plausible; second colors dark green / dark blue.
  - Burst trigger (5 × bus.jpg, name "Anna"): votes {beige: 5} → "Hello Anna, nice to meet you! You have a nice beige shirt."
  - Tracking: stable track ids, per-track votes accumulate.

### Timings (RTX 4060, after warm-up)
| Input | imgsz | YOLO | torso | color (incl. WB) | total |
|---|---|---|---|---|---|
| bus.jpg 810×1080, 3 persons | 640 | 8.5 ms | 0.1 ms | 2.4 ms | 11 ms |
| zidane.jpg 1280×720, 2 persons | 640 | 15.4 ms | 0.1 ms | 5.0 ms | 21 ms |
| webcam 1280×720 (60 frames, tracking) | 320 / 480 / 640 | 14.5 / 24.4 / 28.6 ms | – | – | 14.5 / 24.4 / 30.4 ms |
| burst of 5 frames (bus.jpg) | 640 | – | – | – | 50 ms |

The webcam loop ran at **~10 FPS because the camera delivers ~10 FPS** at 1280×720 (DirectShow);
the pipeline itself would allow ~33 FPS at 640. The 2 s answer budget is easily met on the laptop.

### Decisions made during implementation
- Dominant-bin method only (no k-means): simpler, deterministic, fast; k-means can be added if accuracy needs it.
- Skin and shadow masks are **off by default**: the skin mask removes beige/orange/pink shirts and the
  shadow mask removes black shirts. White balance is **on** and takes its gains from pixels outside all
  person boxes (falls back to the whole frame), clamped to ×1.4.
- Ultralytics tracking auto-installed `lap` from the internet on first use. Fixed: `lap` is pinned in
  `requirements.txt`, and the package forces `YOLO_OFFLINE` / no auto-install (also when ultralytics was imported first).
- White-balance and masks are computed only on the torso bounding rectangle (total time 49 → 11 ms on bus.jpg).
- The root `README.md` (was just the title) got a one-line table pointing to `g2-shirt-color/`.

### Not done / not verified
- **Interactive webcam UI** (window, typed trigger, keys) was not exercised by me — only headless timing
  with the same camera. Please run `.venv\Scripts\python.exe run_webcam.py` and type `my name is <you>`.
- In the headless webcam run, persons/frame was 0 at imgsz 320/480 and 0.85 at 640; probably nobody was in
  front of the camera during the first runs, but smaller imgsz may also miss people at the frame edge — to recheck with you in front of the camera.
- **Accuracy test**: `eval_accuracy.py` is ready but untested on real labeled data — waiting for your
  photos + `labels.csv` in `g2-shirt-color/data/eval/`.
- Colors of real fabrics under lab lighting are untested; thresholds may need tuning after the photo set.

### Next (phase 2, after your OK)
ROS 2 Jazzy node in WSL2 with replay publisher, utterance topic + trigger service, JSON/sentence/annotated topics.

## 6. Phase 2 results (2026-11-29)

### What was built
| File | Purpose |
|---|---|
| `ros2_node.py` | ROS 2 Jazzy node. Subscribes to an image topic (default `/genie_sim/head_front_camera_rgb`) and an optional depth topic. Publishes `/shirt_color/result` (JSON), `/shirt_color/sentence` and `/shirt_color/annotated`. Triggers come from `/shirt_color/utterance` (name parsed; utterances without a name are ignored) and the `/shirt_color/trigger` service (`std_srvs/Trigger`, sentence returned in the response). Modes: `continuous` / `on_demand`, `every_k`, `save_dir`. A single worker thread handles the latest frame, so frames never queue up. The model is warmed up at start. |
| `ros_image.py` | `sensor_msgs/Image` ↔ NumPy without `cv_bridge`. apt `cv_bridge` is built against NumPy 1.x, while we use NumPy 2.5.3. Handles row padding, big-endian, rgb8/bgr8/rgba8/bgra8/mono8, and 16UC1/32FC1 depth. |
| `replay_publisher.py` | Publishes an image folder, video or camera as rgb8 at a fixed rate, letterboxed to 640x400 like the G2, with optional constant fake depth. Stands in for the robot or simulator camera. |
| `docker/Dockerfile.ros` | Our image `g2sc-ros:jazzy`: `ros:jazzy-ros-base` + venv (`--system-site-packages`) with CPU torch 2.14.0, ultralytics 8.4.145, NumPy 2.5.3, `rqt_image_view`. 3.6 GB. The repo is mounted at runtime. |
| `docker/ros_demo.sh` | Automatic end-to-end test: replay → node → topic rate, utterance, service, JSON, saved files |
| `tests/test_ros_image.py` | 5 conversion tests (run without ROS) |
| `.dockerignore`, root `.gitattributes` (`*.sh eol=lf`), `docs/SETUP_LAPTOP.md` phase-2 section, README table | |

### Why Docker instead of WSL2 directly
WSL has only **Ubuntu 26.04**, and ROS 2 Jazzy packages exist only for Ubuntu 24.04. No ROS was installed in
WSL. The laptop runs Genie Sim through `geniesim docker6.2`, i.e. the **`geniesim4`** image (Isaac Sim 6.2),
not `geniesim3`. A small dedicated ROS image keeps AgiBot's images untouched and can run next to the
Genie Sim container on the lab computer (host network, same `ROS_DOMAIN_ID`).

### Validation
- `pytest`: **52 passed** on Windows and **52 passed** inside the container.
- End-to-end in the container, using the two sample images replayed at 10 Hz as 640x400 rgb8 plus a 2 m fake depth image:
  - **continuous**: `/shirt_color/result` at **~8 Hz** average. Utterance "Hi Genie, hello, my name is Anna" → "Hello Anna, nice to meet you! You have a nice black shirt." (votes black 5/5). Service → `success=True`, "Hello! You have a nice black shirt."
  - **on_demand**: no continuous output. Utterance and service both answer in the same way.
  - The JSON contains `distance_m: 2.0` from the depth topic. Annotated trigger frames and JSON were saved to `outputs/ros_demo/`.
  - With 2 images alternating, the burst always picked the zidane frames' black suits; the voting itself works as intended.
- `rqt_image_view` started from the WSL shell with the WSLg X socket and ran without a display error. Whether its window appeared has not been checked.

### Timings (CPU in Docker on the laptop, 640x400 input, imgsz 640)
| Stage | Time |
|---|---|
| YOLO-pose (CPU) | 22 ms |
| torso | 0.2 ms |
| color incl. white balance | 10 ms |
| single frame total | ~35 ms |
| burst of 5 frames (trigger) | 118–134 ms (first trigger before the warm-up fix: 1051 ms) |

A trigger answer takes about 0.5 s to collect 5 frames at 10 Hz plus about 0.13 s of processing. That is well inside the 2 s budget, even on CPU.

### Issues fixed during phase 2
- `timeout` sends SIGTERM, which `ros2 topic hz` ignores when no messages arrive, so the on_demand demo hung for 10 min. Fixed with `timeout -s INT -k 3`.
- The first trigger took 1 s because of the YOLO warm-up. The node now warms up at start.

### Not done / not verified
- CUDA inside the container (the `TORCH_INDEX` build arg and `--gpus all`) was not tested; CPU is fast enough.
- Live webcam into the container was not tested, because the Windows webcam is not available in Docker Desktop. Recorded video files are replayed instead.
- Two separate containers talking over DDS on Docker Desktop's bridge network were not tested. Everything ran inside one container.
- Whether the rqt window is visible has not been confirmed.

### Next (phase 3, after your OK, on the lab computer)
1. Check whether the `geniesim3` scene publishes the head camera, from the RT scene config or the benchmark `app.enable_ros`.
2. Place human characters with recolored shirts at 1, 2 and 3 m (time-box: 2 days), with the billboard as fallback.
3. Write `sim/run_sim.sh` and `docs/ISAAC_SIM.md`.

Facts needed from the lab computer: OS, Docker and NVIDIA versions, and the exact `geniesim3` start commands your team uses.

## 7. Phases 3 and 4 (2026-11-29)

**Change of plan.** There is no lab VM. Isaac Sim runs on the **lab computer**, and you will try the
full version there. Phases 3 and 4 were therefore finished in one go, without the stop after each
phase, and handed over as scripts you run yourself.

### Phase 3: Isaac Sim (`sim/`, `docs/ISAAC_SIM.md`)

| File | Purpose |
|---|---|
| `sim/spawn_people_publish.py` | Standalone Isaac Sim script, run with `omni_python`. Builds the ground, a wall and lights. Adds the G2 robot USD (gravity 0) and a virtual G2 head camera (640x400, fx 304, 1.45 m high, pitched 12° down), or uses the robot's head camera prim. Places 3 characters 1, 2 and 3 m in front of the camera (x = 1.3 / 2.3 / 3.3 m, camera at x = 0.3 m) with red, blue and green upper clothing (photo billboards as fallback). Publishes `/genie_sim/head_front_camera_rgb` (optionally depth) via the `isaacsim.ros2.bridge` Replicator writer, and/or saves PNGs. Writes `scene_inventory.json`. |
| `sim/in_container.sh` | Runs inside the Genie Sim container: creates our venv `.venv-sim` once, starts the scene, waits for the topic, runs `ros2_node.py`, sends the utterance and saves the results. |
| `sim/run_sim.sh` | Runs on the host: copies our folder to `<genie_sim>/g2sc` (a new folder; AgiBot's files are not touched) and starts `in_container.sh` with `docker exec` as your user. |

**Decision: our own standalone script.**

- The Genie Sim benchmark has no hook to add people. `preview` exits after one PNG, and its scenes are tabletop scenes.
- The RT engine renders with OVRtx, and nothing in the repo uses its `characters:` field.

Details and sources are in `docs/ISAAC_SIM.md`.

**Tested on the laptop** in the `geniesim4` image (Isaac Sim 6.2, Kit 110.4), started directly with `docker run`:

- The scene builds: robot USD, virtual camera, and 3 characters loaded from NVIDIA's S3 asset server. The characters are 1.84–1.94 m tall, so no unit correction was needed.
- `--list-characters` lists 22 character USDs on the 6.2 asset server. Their folder names differ from the 5.1 docs, so each person now has both 5.1 and 6.2 candidate paths.
- Recoloring hits exactly the upper-body garments: shirt, vests and reflective strips, lab coat, scrubs shirt. It never touches trousers, shoes, hats, skin or accessories (table in `ISAAC_SIM.md`).

**Not tested:**

- **Rendering.** Docker on WSL2 has no Vulkan: `ERROR_INCOMPATIBLE_DRIVER`, also with `NVIDIA_DRIVER_CAPABILITIES=all`. Isaac Sim rendered 0 frames on the laptop. So these are also untested:
  - PNG saving
  - the ROS 2 publisher and the topic rate
  - the node running on simulated images
  - **whether YOLO-pose detects these characters**
- The facing direction of the characters (`--char-forward`, default `+x`).
- Whether the characters stand or show a T-pose.
- The Isaac Sim **5.1** API path that `geniesim3` uses.
- `run_sim.sh` and `in_container.sh` end to end. Only their shell syntax was checked.

### Phase 4: real robot (`g2_app.py`, `g2_adapter.py`, `webview.py`, `robot/`, `docs/ROBOT_DEPLOY.md`)

| File | Purpose |
|---|---|
| `g2_adapter.py` | `G2Session`, `G2Camera` and `G2Voice` on top of `agibot_gdk`. Camera: head color (JPEG or raw) and depth (mm to m), as in the grasp demo. Voice: English, `play_tts`, and call mode with `get_asr_text` polling and de-duplication. |
| `g2_app.py` | Standalone app. Sources: g2, webcam, video or image folder; continuous or on-demand mode. Triggers: robot speech recognition (a name is required), the browser page, or the terminal. Each trigger runs a 5-frame burst and then speaks (`gdk`) or prints (`print`) the sentence. Writes `results.jsonl` and annotated trigger images, with a cooldown between triggers. |
| `webview.py` | Browser page on port 5001, standard library only: MJPEG stream, last sentence and JSON, a text box and a Trigger button. |
| `robot/check_robot.py` | Read-only check, standard library only. Reports: board guess (Jetson/Thor vs Huixi), OS, Python, torch/CUDA/TensorRT/ONNX Runtime/Ultralytics/lap (system Python and the grasp demo venv), disk, RAM, ports 5000/5001, internet, GDK import, one head color and depth frame (saved), and the Interaction methods with their docstrings. `--speech` also turns audio on, sets volume 70 and speaks once. |
| `robot/install.sh` | Offline, no sudo, never touches the grasp demo or `~/app`. Variant A reuses the grasp demo venv read-only. Variant B builds our own venv from the grasp demo wheelhouse plus `robot/wheelhouse`. Runs a self-test. `--service` installs the systemd user service (not enabled for autostart). |
| `robot/run_robot.sh`, `robot.env.example`, `g2-shirt-color.service` | Start script, its settings, and the service unit |
| `robot/make_wheelhouse.sh`, `robot/make_bundle.py` | Download the aarch64 extras on the PC; build the bundle to copy with `scp` |
| `robot/export_model.sh` | Optional TensorRT engine (Jetson) or ONNX (CPU / Basic board) |
| `g2_shirt_color/pipeline.py` | Tracking falls back to plain detection if `lap` is missing (offline robot venv) |

**Tested:**

- `pytest`: **54 passed**, on Windows and in the Linux container. This includes `test_g2_adapter.py`, which uses a fake `agibot_gdk` (`tests/fake_gdk/`).
- Laptop: `g2_app.py --source outputs/samples` with a browser POST to `/trigger` ("Hi Genie, my name is Anna") gives the right sentence on `/result`. `/stream` sends MJPEG (3.4 MB in 3 s), and the HTML page loads.
- **Robot dry run** (`tests/robot_sim_test.sh`, Linux container with the fake GDK):
  - The bundle builds and unpacks.
  - `check_robot.py --speech` runs.
  - `install.sh --use-grasp-venv` passes its self-test (YOLO 24.5 ms on CPU).
  - `run_robot.sh` starts `g2_app.py --source g2`.
  - A fake speech input ("my name is Anna") gives "Hello Anna, nice to meet you! You have a nice black shirt." and calls `play_tts`.
  - A web trigger ("I am Jonas") gives the matching sentence.
  - `/result` and `/stream` work, and `results.jsonl` has 2 lines.
- `aarch64` / `cp312` wheels exist for `ultralytics==8.4.145`, `lap==0.5.14` and `pyyaml==6.0.4` (downloaded with `pip download --platform`).

**Not tested (needs the real G2):**

- how the real GDK behaves: frame encoding, speech recognition, speech output, call mode
- the board type
- CUDA or TensorRT on the robot
- the systemd user service and linger
- whether the built-in voice assistant answers at the same time
- Wi-Fi access to port 5001

**Dry-run quirk:** the fake depth is a constant 2 m, so every person is at the same distance. The selection then falls back to "nearest the image center" and picks the black jacket in bus.jpg. With real depth, the closest person wins.

## 8. What you need to do next

1. **Lab computer (simulation):** follow `docs/ISAAC_SIM.md`. Run `geniesim docker5.1 up --headless`, then `bash sim/run_sim.sh ~/genie_sim geniesim3 90`. Bring back:
   - from `~/genie_sim/g2sc/outputs/`: `sim_run/sim.log`, `sim_run/node.log`, 2–3 `sim_frames/*.png` and 2–3 `sim_run/*_trigger.jpg`
   - the Genie Sim `VERSION`

   Watch for people seen from behind (fix with `--char-forward`), T-pose, black PNGs, and `ROS 2 publishing FAILED`.
2. **Robot:** follow `docs/ROBOT_DEPLOY.md`, steps 1–3 first: bundle, `check_robot.py`, then `--speech`. Bring back `robot_check.md` and whether you heard the speech. Install (step 4) only after that.
3. **Accuracy test:** photos plus `labels.csv` in `data/eval/`, then run `eval_accuracy.py`. Include G2 head-camera frames: `check_robot.py` saves one as `robot/head_color_test.jpg`, and the browser page can be used for more.
4. **Webcam UI:** run `run_webcam.py` or `g2_app.py --source webcam` once yourself; I could not check the interactive window.
5. **Push:** done on 2026-11-29 at your request. `main` (`a977476..b454e40`) was pushed to https://github.com/PasisHMM/Agibot-G2; this report update was pushed after that.

Open questions (non-blocking): Genie Sim version on the lab computer (3.5.0 or 3.6.0); whether the lab computer has internet for the NVIDIA character assets; G2 board type; whether the robot can speak at all.

## 9. Your questions from 2026-11-30

**Why WSL2 Jazzy if we use the lab?** You don't need it. Section 3 (the plan) said "WSL2 Jazzy", but that
was replaced while building it: WSL on the laptop is Ubuntu 26.04, and Jazzy doesn't support it. Phase 2
became a Docker image (`g2sc-ros:jazzy`). Its only purpose is to test the ROS 2 node on the laptop
**without** a simulator, using replayed photos. That test already passed. On the lab computer,
`sim/in_container.sh` runs our node **inside the Genie Sim container**, using its own ROS 2 Jazzy, so
neither WSL2 nor our Docker image is involved.

**"VM" in phase 3.** That word was out of date and has been corrected in section 3. Nothing in the scripts
depends on a VM. They need a Linux machine with an NVIDIA GPU and driver, Docker with GPU support, the
`geniesim` CLI and the `geniesim3` image. A physical lab PC is actually the better case: Isaac Sim gets
direct Vulkan/RTX access, which is exactly what was missing on the laptop.

**Will it work?** Honest status:

| Part | Confidence | Why / fallback |
|---|---|---|
| Starting the Genie Sim container, copying our folder | high | standard `geniesim docker5.1 up` and `docker exec`, same as `geniesim docker5.1 into` |
| Scene build, robot, people, shirt recoloring | high | tested on Isaac Sim 6.2. On 5.1 the same USD calls apply; character paths have 5.1 variants |
| Rendering the camera to PNGs | medium | standard Replicator `rgb` annotator. Kit token workaround included. Not run yet on any GPU machine |
| ROS 2 topic from Isaac Sim, and our node receiving it | medium | standard `isaacsim.ros2.bridge` writer. DDS/RMW settings inside the container are the risk. Fallback: `--no-ros --save-every 30`, then `run_images.py outputs/sim_frames` (same analysis, offline) |
| YOLO-pose detecting the 3D characters | medium | characters are realistic, but untested. If they are not detected, or show a T-pose: billboard fallback (`--people billboard`) |
| Characters facing the camera | unknown | one flag (`--char-forward`) fixes it. Check the first PNG |
| Lab computer needs internet | required | character assets come from NVIDIA's server, and the first run installs Python packages |

**How to test it, in order.** Each step only needs the previous one to work.

1. On the lab computer: `cd ~/genie_sim && geniesim docker5.1 up --headless`.
2. **Quick render test, about 5 minutes, no ROS:**
   ```bash
   geniesim docker5.1 into
   cd /workspace && git clone https://github.com/PasisHMM/Agibot-G2.git g2repo   # or copy the folder
   cd g2repo/g2-shirt-color
   omni_python sim/spawn_people_publish.py --headless --no-ros --save-every 30 --frames 300 --out outputs/sim_frames
   ```
   Look at `outputs/sim_frames/sim_*.png`. Are the people visible, facing the camera, with red, blue and green shirts?
3. If the PNGs look right, analyze them offline with our module. In the same container, set up the venv once (`bash sim/in_container.sh` does that), or copy the PNGs to the laptop and run `run_images.py outputs\sim_frames`.
4. Full live demo: `bash sim/run_sim.sh ~/genie_sim geniesim3 90` on the host (`docs/ISAAC_SIM.md`).
5. Bring back the logs and images listed in section 8.

## 10. Second check of code against docs, and lab tutorial (2026-11-30)

I re-read the code and checked it against the claims in this report, the README and the docs. Mismatches
and real bugs found, all fixed:

| # | Found | Severity | Fix |
|---|---|---|---|
| 1 | The virtual camera sat at (0, 0, 1.45) m. The G2 robot USD also stands at the origin, so the camera was **inside the robot's head mesh** and would have rendered a blocked image. The robot USD shows the real head camera about 10 cm in front of `head_link3`. | **bug** | New `--cam-x` (default 0.3 m) puts the camera in front of the head. People moved to x = 1.3 / 2.3 / 3.3 m, which is exactly 1 / 2 / 3 m from the camera, as agreed in Q4. The old positions were 1.0 / 1.8 / 2.7 m. The billboard spots moved the same way. |
| 2 | The fallback "Kit version → asset server" mapped Kit 107 to Isaac **6.2**. Isaac Sim 5.1 uses Kit 107, so on `geniesim3` the people would have been looked up on the 6.2 server whenever the normal asset-root lookup fails. | **bug** (fallback only) | Kit 107 → 5.1, Kit 108–111 → 6.2 (6.2 = Kit 110, as seen on the laptop) |
| 3 | `python3 -m venv` fails in containers without the `python3-venv` package, which would stop the first run. | risk | `sim/setup_venv.sh` falls back to `--without-pip` and uses the system pip through `--system-site-packages`. `in_container.sh` now calls it. |
| 4 | `run_sim.sh` needed `rsync`. | risk | Falls back to `tar` if `rsync` is missing. |
| 5 | The robot USD may bring its own physics scene with gravity. | risk | Every physics scene gets gravity 0 after loading. The script also logs the robot's bounding box (`robot bbox ...`). |
| 6 | `SETUP_LAPTOP.md` said "47 passed". | doc | Now 54. |
| 7 | The README said "This project is therefore AGPL-3.0", but there is no LICENSE file. | doc | Reworded: the AGPL-3.0 LICENSE file still has to be added before sharing further. **Open item for you.** |
| 8 | `ISAAC_SIM.md` claimed `average rate: ~30` and old distances. | doc | Rate now "10–30, depends on the GPU"; distances updated; `--cam-x` documented. |
| 9 | `ROBOT_DEPLOY.md` used `bash robot/make_wheelhouse.sh` without saying where to run it. | doc | Notes "Git Bash or WSL". |

Checked and found consistent:

- Agreed decisions Q4–Q17: the 5-frame burst, closest-facing selection, the 13 colors with prefixes, the 35 % pattern rule and the 50 % / 150 px "sure" rule, white balance from background pixels, the optional depth cut-off at 3.5 m, every-k processing, the browser page on 5001, text-only fallback, offline model loading with pinned hashes, and the ROS topics and service names.
- All numbers in sections 5–7 match the logs they came from.

Tests after the fixes: 54 passed (Windows). Shell syntax checked for all `sim/` and `robot/` scripts.

**Not re-verified:** the camera-position fix could not be rendered. Docker Desktop on the laptop was
paused, and rendering does not work in WSL2 Docker anyway. The first PNGs on the lab computer will
show whether the view is clear.

**New:** `docs/LAB_TUTORIAL.md` is a step-by-step guide for the lab computer, Parts 0–7. Each part says
where to run it (HOST or CONTAINER), what output to expect, a checkpoint, and what to do if it fails.
The order goes from least to most dependent: render-only PNG test → offline analysis of those PNGs → full live ROS 2 demo.

## 11. Laptop tutorial (2026-11-30)

**New:** `docs/LAPTOP_TUTORIAL.md` is a step-by-step Windows guide for running the color detection on
your own laptop. It needs no robot, no Isaac Sim and no ROS. Each part ends with a checkpoint:

| Part | Content |
|---|---|
| 0–4 | Setup: uv, venv, packages, models, self-test |
| 5 | Photos |
| 6 | Live webcam, including the typed "my name is …" trigger |
| 7 | The robot app (`g2_app.py --source webcam`) with its browser page at http://localhost:5001 |
| 8 | Accuracy test on your own labeled photos |
| 9 | Tuning colors with your own config file |
| 10 | Optional ROS 2 Docker test |
|  | Troubleshooting |

Commands checked on this laptop before writing the tutorial:

- Package check: `True 8.4.145`.
- Copying and analyzing the sample images: bus.jpg → beige, zidane.jpg → black.
- `eval_accuracy.py` on a 2-image labeled set, run to test the script. It was untested until now. It wrote `eval_report.md` as described: 1 of 2 correct. The suit labeled "dark blue" was predicted "black", which the error table showed correctly.

Not checked by me: the interactive webcam window and the browser page with a live webcam. The browser
page itself was tested earlier with a folder source.

## 12. Lab tutorial Part 3 failed: "Errno 2 No such file or directory" (2026-11-30)

**Probable cause.** This is a deduction; the full error text was not available.

- The `[Errno 2]` form is Python's "can't open file", so `omni_python` did not find `sim/spawn_people_publish.py` inside the container.
- The tutorial copied our code to a hard-coded `~/genie_sim/g2sc`. The container mounts **the real Genie Sim checkout** at `/workspace`.
- On your laptop that checkout is `~/geniesim_workspace/genie_sim`. On the lab computer it is probably not `~/genie_sim` either.
- Because Part 1 used `mkdir -p`, it silently created a new, unused `~/genie_sim` folder.

**Fix:**

- New `sim/copy_to_container.sh` asks Docker which host folder is mounted at `/workspace` (`docker inspect`), copies our code there as `g2sc`, and checks that the container sees `/workspace/g2sc/sim/spawn_people_publish.py`. It saves the folder for later steps (`sim/.genie_path`, git-ignored).
- `sim/run_sim.sh` uses it and no longer needs a path. The old call with a path still works; the path is ignored.
- `LAB_TUTORIAL.md`:
  - Part 2 now starts the container and then runs `copy_to_container.sh`.
  - All host paths use `$G2SC` instead of `~/genie_sim/g2sc`.
  - Part 3 checks `ls sim/spawn_people_publish.py` first.
  - The troubleshooting table has a row for this error.

**Not tested:** `copy_to_container.sh` needs a running `geniesim3` container; Docker on the laptop is paused. Its shell syntax was checked.

## 13. Lab Part 3, second attempt (2026-11-30)

What your terminal output shows:

- The prompt `isaac-sim@Precision-5860-Tower:/workspace$` means you were **already inside** the container.
- `cd <GENIE> && ...` was typed literally, which gave `syntax error near unexpected token '&&'`.
- `/workspace/g2sc` did not exist, so Part 2's copy step (`git pull` + `copy_to_container.sh`) had not run on the HOST yet.
- As a result, `omni_python` looked for `/workspace/sim/...`.

Fix in `LAB_TUTORIAL.md`:

- Part 3 now splits "open the container (HOST)" from "run in the container", and explains what the prompt looks like in each.
- There are no `<GENIE>` placeholders left in any command. After Part 2, every command reads the folder from `sim/.genie_path`.
- Two new troubleshooting rows cover these two messages.

## 14. Lab: host/container confusion (2026-11-30)

A host-only command (`geniesim docker5.1 into`) was run **inside** the container again. The prompt
`isaac-sim@...` shows the container. To remove the host/container switching, `LAB_TUTORIAL.md` now
has **Part 2B: everything inside the container**:

- `git clone` (or `curl` + `tar`) into `/workspace/Agibot-G2`;
- download the models with `omni_python scripts/download_models.py`;
- run Part 3 from `/workspace/Agibot-G2/g2-shirt-color`;
- for Part 5, run `bash sim/in_container.sh` directly instead of `run_sim.sh`.

A troubleshooting row explains the `cannot be used inside the container` message.
`download_models.py` uses only the standard library, so `omni_python` can run it; this was not tested
in the container.

## 15. Lab: Isaac Sim 5.1 numpy failure (2026-11-30)

**What the log shows:**

- At about 1.4 s, Kit's **prebundled** numpy (`/isaac-sim/extscache/omni.kit.pip_archive-…/pip_prebundle/numpy`) fails with `ImportError: libgfortran-040039e1.so.5.0.0: cannot open shared object file`.
- Because of that, `omni.mdl.pymdl`, `omni.kit.numpy.common` and `omni.isaac.dynamic_control` fail to load, and Isaac Sim shuts down after about 10 s.
- The numpy in Isaac Sim's own site-packages is fine (`omni_python -c "import numpy"` gives 1.26.4). Genie Sim's Dockerfile force-reinstalls numpy 1.26.4 there.
- So this is a problem in the `geniesim3` image or environment, not in our script; the failure happens before our code runs.

**Fix:**

- New `sim/omni_run.sh` finds `libgfortran-040039e1.so*` in the container. numpy 1.26.4 wheels ship it in `numpy.libs/`.
- It adds that folder to `LD_LIBRARY_PATH`. The `omni_python` wrapper only strips `/opt/ros` entries, so this setting survives.
- It then runs `omni_python`.
- `in_container.sh` and `LAB_TUTORIAL.md` now use it.

**Not confirmed** until it runs on the lab computer. If the library is not found anywhere, the next step is to check whether Genie Sim's own benchmark (`geniesim benchmark run …`) shows the same error on that machine. If it does, the image is broken, and pulling or rebuilding `geniesim3` would be the fix.

Also answered: our command starts Isaac Sim itself, headless, with no window. Nothing has to be launched first besides the container.

**Confirmed on the lab computer (2026-11-30).** The workaround works. On `geniesim3`, with Kit
107.3.3 (Isaac Sim 5.1) and the asset server `.../Assets/Isaac/5.1`:

- `libgfortran-040039e1.so.5.0.0` was found in `/isaac-sim/kit/python/lib/python3.11/site-packages/numpy.libs/`.
- With that folder on `LD_LIBRARY_PATH`, the log has 0 libgfortran errors.
- **First successful Isaac Sim 5.1 run:**
  - robot loaded; bounding box x −0.37…0.38 m, y −1.09…1.09 m, height 1.79 m;
  - virtual camera at x = 0.3 m;
  - all 3 characters loaded and recolored (3/8, 3/9 and 2/7 meshes), heights 1.84–1.94 m;
  - **35.8 fps**, 400 frames, 11 PNGs saved, about 56 s in total.

This also confirms that the 5.1 character paths, the recoloring, the Kit token workaround and PNG
saving all work on 5.1.

**Still to check:**

- What the PNGs show: whether the people face the camera, whether they are in a T-pose, and whether the robot covers part of the view. The robot's front reaches x = 0.38 m, just in front of the camera at x = 0.3 m. If it shows in the picture, use `--cam-x 0.5`.
- Part 4: YOLO on the simulated frames.
- Part 5: the ROS 2 topic.

## 16. Viewing the scene in the Isaac Sim GUI (2026-11-30)

- New option `--save-usd FILE`: after building the scene, the script exports the stage. It contains the robot reference, people, recolored materials, camera and lights.
- `LAB_TUTORIAL.md` Part 3B explains two ways to view the scene:
  1. **Live window**: restart the container with the GUI (`geniesim docker5.1 up`, no `--headless`, plus `xhost +local:` if needed), then run the script without `--headless`/`--frames`. To see the robot's view, switch the viewport camera to `G2HeadCam`.
  2. **Saved USD**: open the exported file later via File → Open in Isaac Sim (`isaacsim` alias in the container).
- Not tested: whether the GUI start works on the lab computer (display / X11 access from the container), and the `--save-usd` export. The export uses the standard `Sdf.Layer.Export` call.

**GUI run confirmed on the lab computer (2026-11-30).**

- The Isaac Sim 5.1 window shows the scene as intended:
  - ground and wall;
  - the G2 robot, with arms stretched out;
  - three people whose upper clothing is recolored **red** (construction worker), **blue** (police) and **green** (lab coat);
  - trousers, shoes, hats and skin unchanged;
  - the Stage tree with `G2HeadCam`, `Person0..2` and `genie`.
- The people stand in a **T-pose**, arms out to the sides, because no animation is loaded.
- Still open: whether they face the robot camera. In the screenshot's perspective view the lab coat's front (badge) seems to face the same way as the robot, which would mean they turn their backs to the camera. To be checked in the `G2HeadCam` view. If it is their backs, use `--char-forward -x`.

**Bug found in the lab:** `--char-forward -y` failed with `expected one argument`. argparse reads a
value that starts with `-` as a new option. The docs had suggested exactly that form.

- **Workaround now:** write it as `--char-forward=-y`.
- **Fix:** `parse_args()` now joins `--char-forward -x/-y/+x/+y` into one argument before parsing. All four forms were tested on the laptop.

**Facing direction confirmed:** with `--char-forward=-y`, the people face the G2 head camera
(checked in the `G2HeadCam` view on the lab computer). This is now the default
(`CHAR_FORWARD_DEFAULT = "-y"`), so the option is no longer needed.

## 17. Live demo worked; one-command demo with people around the robot (2026-12-03)

**Confirmed on the lab computer:** the full live chain works.

- The Isaac Sim 5.1 camera is published as a ROS 2 topic.
- Our `ros2_node.py` runs in `.venv-sim` inside the container and subscribes to it.
- An utterance on `/shirt_color/utterance` produced the spoken sentence; you reported it "worked perfectly".
- The one earlier hiccup was that the node had not been started yet, so `ros2 topic pub` kept waiting for a subscriber.

**New, as you asked:**

| File | What |
|---|---|
| `sim/spawn_people_publish.py` | `--layout around`: the people stand on a circle around the robot. Angles 0/120/240°, radii 1.5/2.0/2.5 m; both can be changed with `--around-angles` / `--around-radii`. They face the robot's axis. In this layout three more walls close the room. `--cam-motion sweep`: the virtual head camera turns around the robot axis to each person and stays `--dwell` s (default 8; the demo uses 10), turning at `--turn-speed` 30°/s. It prints `looking at person i (color) at d m` on arrival. `--cam-motion spin` turns continuously. The robot model turns with the camera: its physics payload is unloaded so PhysX does not hold it, and an outermost `rotateZ` op is added. `--no-rotate-robot` turns this off. |
| `sim/demo_around.sh` | One-command launcher **inside the container**. Checks first: container, Isaac Sim / ROS 2, venv and model (created or repaired if needed), DISPLAY (headless otherwise), stops our leftover processes, restarts the ROS 2 daemon. Then it starts in order, waiting for each step and failing with a clear message and the log tail: (1) Isaac Sim, up to 20 min, (2) camera topic has images, up to 60 s, (3) our node is `ready`, up to 2 min, (4) `rqt_image_view` if installed, (5) one greeting per arrival at a person, with names Anna, Max, Lena, … The answers are collected in `answers.txt`. Ctrl+C or closing the window stops everything. Results go to `outputs/demo_<time>/`. |
| `docs/LAB_TUTORIAL.md` | New Part 5B, "One-command demo" |

**Tested here:**

- The camera math: yaw 0 / 90 / 120° gives the right position and viewing direction.
- The circle positions: (1.5, 0), (−1.0, 1.73), (−1.25, −2.17).
- The sweep state machine with a fake clock: it holds, turns the same way round, announces each person, and loops red → blue → green → red.
- Shell and Python syntax; 54 tests passed.

**Not tested:** the new scene and the launcher in Isaac Sim, because Docker on the laptop is not running, and rendering does not work there anyway. In particular, whether unloading the physics payload makes the robot turn cleanly; if it does not, use `--no-rotate-robot`. Also not tested: whether `rqt_image_view` exists in the container.

## 18. One-click start on the lab PC (2026-12-03)

New scripts for the **host** (lab Linux PC):

| File | What |
|---|---|
| `sim/lab_start.sh` | Checks first: that it runs on the host, Docker access, the `geniesim` CLI (also in `~/.local/bin` and conda), and the Genie Sim folder. The folder is searched in this order: `GENIE_DIR`, the repo's parent folders, the running container's `/workspace` mount, `~/geniesim_workspace/genie_sim`, `~/genie_sim`. Then it runs `xhost +local:` and `geniesim docker5.1 up`. A container already running without a window is restarted with one. It waits until the container is ready, then runs `git pull --ff-only`; if that fails it continues with a message. If the repo is not inside the Genie Sim folder, it copies our code in with `copy_to_container.sh`. Finally it runs `docker exec -it … bash -lc "bash sim/demo_around.sh"` as your user, which is the same as `geniesim docker5.1 into`. Options are passed through to the demo. |
| `sim/lab_stop.sh` | `geniesim docker5.1 down` (falls back to `docker stop`) |
| `sim/lab_terminal.sh` | Run by the icons: runs start or stop and keeps the terminal open at the end |
| `sim/install_desktop_shortcut.sh` | Run once: creates "G2 Shirt Color Demo" and "G2 Shirt Color Stop" `.desktop` icons on the desktop and in the app menu, for gnome-terminal, konsole, xfce4-terminal or xterm, and marks them trusted |
| `docs/LAB_TUTORIAL.md` | New Part 5C |

**Tested in WSL Ubuntu**, with a fake `gnome-terminal` and a path containing a space:

- The installer writes both icons with a correct `Exec` line.
- `lab_start.sh` stops with a clear message when Docker is missing or unreachable.
- All scripts pass the syntax check.

**Not tested on the lab PC:** the double-click itself (GNOME "Allow Launching"), the container
restart with a window, and `docker exec -it` from an icon terminal.

## 19. Genie-02 GDK v2.1.0 user manual (your PDF, 2026-12-04)

`Genie-02-GDK-v2.1.0.pdf` is AgiBot's developer manual for the G2 SDK (`agibot_gdk`), 48 pages, English
with Chinese code comments. The file is not committed, because it is AgiBot's document. What it contains:

| Chapter | Content |
|---|---|
| 3. Quick start | Network setup: Debug port, PC static IP `10.42.1.10–99`, robot `10.42.1.101`, SSH user `agi`. Two install modes: **local deployment** (on the robot, `cd app; source env.sh`) and **hybrid deployment** (on a developer PC with Ubuntu 22.04 x86_64: `curl -sSL http://10.42.1.101:8849/install.sh \| bash`). Examples via `install_example.sh` (Python, C++, ROS). |
| 4. Use | ROS 2 **Humble**. The robot sends ROS 2 messages only when a GDK "forwarding node" runs, e.g. `ros2 launch gdk_camera camera.launch`. Python: `pip install protobuf==5.28.3`, `source ~/.cache/agibot/app/env.sh` (hybrid) or `/home/agi/app/env.sh` (local), then `import agibot_gdk`. |
| 5.1 ROS 2 | Camera topics `/camera/head_color`, `/camera/head_depth`, `/camera/head_stereo_*`, `/camera/head_*_fisheye`, `/camera/hand_left/right` (`sensor_msgs/Image`). Also controller, IMU and lidar nodes. |
| 5.2 Python | `RobotBody`, `MotionControl` (incl. `joint_control_request`: joint names, positions, velocities), `Imu`, `Lidar`, **`Camera`** (`get_latest_image`, `get_nearest_image`, `get_image_shape`, `get_image_fps`, `get_image_latency`), `Slam`, `Pnc`, `Map` |
| 5.3 C++ | The same interfaces for C++ |

**What it means for our project:**

1. **Camera: confirmed.** Our way of reading the head camera (`Camera()` → `get_latest_image(CameraType.kHeadColor, timeout)`, depth via `kHeadDepth`) is exactly the documented API.
   - **Fix made:** the manual says the `Image` has `encoding` = `UNCOMPRESSED`/`JPEG`/`PNG` and a separate `color_format` = `RGB`/`BGR`/`GRAY8`. Our decoder judged RGB vs BGR only from `encoding`. For an `UNCOMPRESSED` + `RGB` image it would have **swapped red and blue**, which is fatal for a color detector.
   - `g2_adapter.decode_color` now uses `color_format` and also handles PNG. There are 3 new test cases.
   - The camera start-up wait is now 3 s, as the manual recommends; it was 2 s.
2. **Hybrid deployment is a way around "can't run code on the robot".** The GDK can be installed on a PC that is connected to the robot's Debug port by cable. `g2_app.py --source g2` could then run on that PC: our code unchanged, with the camera coming over the network. The manual names Ubuntu 22.04 x86_64. This is good for testing; the final goal stays "standalone on the robot".
3. **ROS 2 route on the real robot:** after `ros2 launch gdk_camera camera.launch`, the head camera is the topic `/camera/head_color`. Our `ros2_node.py` can then be used unchanged with `-p image_topic:=/camera/head_color`. Caveat: the robot uses ROS 2 Humble and our node is tested on Jazzy, and messages across ROS distros are not guaranteed to work. Running the node with Humble, or on the robot itself, is the safe way.
4. **No speech in this GDK version.** v2.1.0 has **no `Interaction` class** (no `play_tts` / `get_asr_text`). Those come from the robotfaq API page, which describes a newer GDK; the grasp demo uses GDK v3.38. If your robot runs a GDK this old, the robot cannot speak through our code, and the agreed fallback (text on the browser page) applies. `robot/check_robot.py` shows which classes the installed GDK has.
5. **Turning the real robot's head:** `MotionControl.joint_control_request` can move joints, including head or waist, by name. That would let the real robot "look around" like in the simulation. Not implemented: moving the robot is a safety-relevant step, and the joint names have to be read from the robot first (`RobotBody().get_state(...)`).

Tests: 54 passed (the adapter tests now include the v2.1.0 image formats).
