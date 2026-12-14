# 2026-12-14 – Lab readiness fixes (arms-down pose, dark colors, camera tutorial, launcher audit)

Branch `feature/isaac-sim-llama-integration` (continues [2026-12-14-isaac-sim-llama-integration.md](2026-12-14-isaac-sim-llama-integration.md)).
Not merged into `main`. Camera tutorial: [`docs/ISAAC_SIM_CAMERA_TUTORIAL.md`](../ISAAC_SIM_CAMERA_TUTORIAL.md).

**Not tested (no renderer, ROS 2, Ollama or lab GPU on the development laptop):** Isaac Sim rendering, the arms-down
pose on the real NVIDIA characters, any camera type inside Isaac Sim, real camera movement, ROS 2 topics, GPU
inference, real Llama generation, a full `demo_full.sh` run. AGIBOT GDK / physical robot: not touched.

## 1. Implemented corrections

| Priority | Correction |
|---|---|
| 1 Pose | `--pose arms_down` (default) / `original`. `sim/armpose.py` reads the Skeleton's `joints` and `restTransforms` (or derives them from `bindTransforms`), finds the left/right upper-arm joints by name (CC `L_Upperarm`, Mixamo `LeftArm`, `upperarm_l`, override `--arm-joints`), measures the upper-arm direction in world space, and rotates only that joint about the shoulder so the arm hangs `--arm-angle` 12° from vertical, **outwards** (keeps the torso ROI free). Only roughly horizontal arms are changed. One time-independent `SkelAnimation` (all joints; rest values except the two upper arms) bound with `skel:animationSource` on the SkelRoot. Geometry, skin weights and materials are untouched. The pose is re-read through `UsdSkel.SkeletonQuery` and logged (`check ... ok`). Any failure leaves that character in its original pose (`DEGRADED MODE` line); the scene keeps running. The Biped_Setup / AnimationGraph code was removed; `--animation` remains as a hidden alias. |
| 1 Diagnostic | `sim/pose_check.py`: one character, renders `pose_original.png` and `pose_arms_down.png` (omni_python), or `--usd-only --usd file` with plain OpenUSD. |
| 2 Colors | Root cause found (section 4): black decided by brightness alone. Added a dark-chroma rule and a scene-relative exposure gain; new `scripts/color_diagnostics.py`. `unknown` logic unchanged. |
| 3 Camera tutorial | `docs/ISAAC_SIM_CAMERA_TUTORIAL.md` (sections 1–8). Linked from the lab tutorial, `ISAAC_SIM.md`, README. |
| 4 Launcher | `demo_full.sh`: forwards `--pose`, `--arm-angle`, `--mount-offset`, `--camera-path` (`--camera`, `--mount-link` were already forwarded); `--sim-only`; options missing a value exit 2 (before: endless loop); cleanup trap installed before S0; `command.txt`; restart commands quoted with `printf %q`; camera readiness falls back to one best-effort message and no longer aborts on a QoS-only `hz` miss; UDP camera-control probe; `ros2_node` logs the first frame (size, encoding, frame_id, brightness) and warns `BLACK FRAME`; 15 s graceful stop for Isaac Sim; `scene_inventory.json` copied to the run folder. |
| 5 Diagnostics | Lab tutorial section "Independent diagnostics": 12 steps with command, expected output and recovery. Sim and YOLO run without Llama (`--no-llm`, `--sim-only`). |
| 6 Evidence | `camera_state.jsonl` now holds the camera prim's world position and viewing direction, kind, yaw/tilt support; pose setting in `ground_truth.json`, per-character pose result in `scene_inventory.json`; lab tutorial lists what is saved when a run stops early. |

## 2. Files

Modified: `sim/spawn_people_publish.py`, `sim/demo_full.sh`, `ros2_node.py`, `g2_shirt_color/color.py`,
`g2_shirt_color/pipeline.py`, `configs/default.yaml`, `tests/test_color_robust.py`,
`tests/test_dashboard_eval_scripts.py`, `docs/ISAAC_SIM_LLAMA_LAB_TUTORIAL.md`, `docs/ISAAC_SIM.md`, `README.md`.
Created: `sim/armpose.py`, `sim/pose_check.py`, `scripts/color_diagnostics.py`, `tests/test_armpose.py`,
`docs/ISAAC_SIM_CAMERA_TUTORIAL.md`, this report.

## 3. Offline / mock tests

| Run | Result |
|---|---|
| Project venv (`pytest`) | **129 passed, 1 skipped** (the skip is `test_armpose.py`: no `pxr` in the project venv) |
| Scratch venv with `usd-core` 0.26.11 (real OpenUSD), `tests/test_armpose.py` | **5 passed** |
| `pose_check.py --usd-only` on a synthetic T-pose character (Y-up, cm, rotated 130°, in a Z-up stage) | both arms found, rotated 78°, USD check 12.0° from down, upper arm 0.28 m |
| `demo_full.sh` argument handling (Git Bash) | `--help` 0; bad `--pose`, bad `--camera`, unknown option, `--scene` without value: exit 2 |

The arm-pose tests use the real UsdSkel API (Topology, Skeleton, Animation, BindingAPI, Cache, SkeletonQuery) but a
synthetic skeleton; the NVIDIA character skeletons were not available offline. `usd-core` was installed only in a
scratch environment under `%TEMP%`, not in the project venv or the requirements.

## 4. Color classification: investigation and actual before / after

Data: `outputs/myphotos/` (6 images, game screenshots, not committed) and `outputs/tut_samples/` (bus.jpg, zidane.jpg).
The 6 images had no labels. **Labels were assigned by the assistant by looking at the images** (written to
`outputs/myphotos/labels.csv`; red, red, brown, green, brown, red); they are not independent ground truth. Multicolor
garments got the dominant color as label.

Findings (diagnostics in `outputs/color_diag/`, panels per person + `diagnostics.json`):

- The screenshots are strongly **underexposed**: median pixel value 10–78 (e.g. `screenshot_260307`: median 10,
  99th percentile 76). Torso pixels are dark but clearly colored, e.g. the red tunic averages RGB (47, 15, 17),
  V = 47.
- Per pixel, `V < v_black (60)` → black **before** saturation is considered. So every dark red / brown / green
  pixel was black. This is the cause, not RGB/BGR (checked: torso means match the visible colors in BGR order).
- Ablation per person (`variants` in `diagnostics.json`): switching off the new dark-chroma rule turns
  251013 and 251114 back to black; switching off exposure normalization keeps the hue but lowers confidence;
  **arm masking and V-trimming did not change any decision** on these images (trimming flips bus.jpg between beige and
  brown, a near tie). Temporal smoothing does not apply to single images.
- zidane.jpg ("dark blue" suit): torso Lab chroma ≈ 2 at L ≈ 7 — the pixels are practically neutral. The pixel data
  do not support "dark blue"; it stays black, and no rule was added to force it.

Fix (not tuned to one image; the same rule for all colors): a dark pixel keeps its hue when its channel spread
`max−min ≥ 16` and `V ≥ 20` (spread of black fabric with sensor noise stays below this; below V 20 everything is black);
plus a frame-level exposure gain (75th-percentile brightness → 140, never darkening, cap 4×), so "black" means dark
relative to the scene.

| Data set | `main` (da2f795) | branch before this fix (d1a6c67) | now |
|---|---|---|---|
| myphotos, base color correct | 0 / 6 (all "black") | 0 / 6 (all "black") | **4 / 6** (dark red ✓, brown ✗ (label red, red/ochre jacket), dark brown ✓, black ✗ (green hood), brown ✓, red ✓) |
| tut_samples | 1 / 2 (bus beige ✓, zidane black ✗) | 1 / 2 | 1 / 2 (unchanged) |
| genuine black in these images (bus.jpg person 3, zidane suit) | black | black | black |

This is a small, self-labeled, synthetic-graphics sample: it shows the cause is fixed, not a general accuracy figure.
The green hood remains black (green 0.36 + cyan 0.12 vs black 0.51 of the torso; a higher exposure target fixes it, but
that would be tuning to one image, so it was not done). The simulation evaluation (S10) is the planned measurement.

## 5. Officially checked APIs

OpenUSD docs (openusd.org/release/api): Skeleton `restTransforms` = rest pose in **local** space, `bindTransforms` =
**world** space; SkelAnimation bound "using the skel:animationSource property of UsdSkelBindingAPI", inherited down
namespace, example on the model/root prim; sparse animation → "fallback values are taken from the rest pose"; animation
joint data in joint-local space, joint order may differ from the Skeleton. Python names used
(`UsdSkel.Topology.GetParentIndices`, `UsdSkel.DecomposeTransforms`, `UsdSkel.Cache.Populate/GetSkelQuery`,
`SkeletonQuery.ComputeJointSkelTransforms`) were confirmed by running them in usd-core 0.26.11.
Omniverse Kit viewport docs: camera menu entries **Cameras** ("view through the selected camera") and
**Perspective**; Stage panel; **F** frames the selected prim. **Not confirmed:** the Isaac Sim 5.1 viewport page (404),
the "Window → Viewport → Viewport 2" menu path, and whether the Isaac Sim 5.1 RTX renderer applies a static
SkelAnimation to the NVIDIA characters (this is the main lab test).

## 6. Remaining lab-only tests

1. `sim/pose_check.py` (diagnostics 3): joints found on the real characters? arms down in the PNG?
2. Isaac Sim rendering, then each camera type with `--sim-only` (diagnostics 2, 4–6); read the robot camera/link lines.
3. Camera control inside Isaac Sim (diagnostics 9), dashboard (10).
4. ROS 2 topic, YOLO on the GPU (`YOLO device: cuda:0`), `first frame` line (7, 8).
5. Ollama + llama3.2:3b (11), full run (12), evaluation runs and export.

## 7. Known blockers / risks

- If the renderer ignores the static SkelAnimation, the arms stay up even though the USD check passes. Fallback:
  `--pose original` (the old, working T-pose demo). No further animation work was done, as requested.
- Character joint names may not match the patterns → `--arm-joints` with names from `scene_inventory.json`.
- Mounted camera link `/genie/head_link3` and offset are unverified; instance proxies block child prims (automatic
  fallback to the virtual camera).
- No live switching between camera types (restart, ~1 min).

## 8. Commands for tomorrow

```bash
cd ~/Agibot-G2 && git fetch origin && git checkout feature/isaac-sim-llama-integration && git pull --ff-only
bash g2-shirt-color/sim/demo_full.sh --check
# CONTAINER (geniesim docker5.1 into; cd /workspace/g2sc):
bash sim/omni_run.sh sim/pose_check.py --headless --kit-dir /workspace/.kit --out outputs/pose_check
# HOST or CONTAINER:
bash g2-shirt-color/sim/demo_full.sh --scene basic --camera virtual --sim-only
bash g2-shirt-color/sim/demo_full.sh --scene basic --no-llm
bash g2-shirt-color/sim/demo_full.sh --scene basic                     # + Llama, dashboard http://127.0.0.1:8080
bash g2-shirt-color/sim/demo_full.sh --scene basic --camera mounted --sim-only
bash g2-shirt-color/sim/demo_full.sh --scene basic --camera robot --sim-only
bash g2-shirt-color/sim/export_run.sh
```

Fallbacks: `--pose original`, `--no-llm`, `--llm-cpu`, `--yolo-device cpu`, `--no-dashboard`,
`bash g2-shirt-color/sim/lab_start.sh` (old demo).

## 9. Git

Commits on `feature/isaac-sim-llama-integration` after `d1a6c67`:

- `79168e0` Sim: static arms-down pose with plain UsdSkel instead of the animation graph
- `4837199` Color: dark chromatic clothing no longer forced to black
- `b1e2883` demo_full.sh: lab audit fixes
- `07bd60a` Docs: camera tutorial, arms-down pose, independent diagnostics, evidence list
- a final commit adding this report

Pushed to `origin/feature/isaac-sim-llama-integration` together with this report (see `git log origin/...`).
`main` untouched; no pull request opened. Review: https://github.com/PasisHMM/Agibot-G2/pull/new/feature/isaac-sim-llama-integration
