# 2026-12-14 – Complete G2 with two OmniHand Pro 2025 (independent scenario)

Branch `feature/isaac-sim-llama-integration`. Tutorial: [`g2-gestures/ROBOT_OMNIHAND_TUTORIAL.md`](../../ROBOT_OMNIHAND_TUTORIAL.md).

**Not observed:** no Isaac Sim, renderer, GPU or lab asset was available. The assembly of the REAL G2 and OmniHand
assets, rendering, physical attachment, arm / wrist / finger motion, the omni.ui panel, cameras, screenshots and
container start-up are lab tests. Offline tests use synthetic USD files and fake articulations.

## 1. Implemented

| Feature | Where |
|---|---|
| Separate launcher: host/container detection, starts `geniesim3` with the `geniesim` CLI only if not running (never restarts it; no-DISPLAY → headless with a warning), copies `g2-gestures` into the `/workspace` mount, translates host asset paths, warns about other Isaac Sim processes (never stops them), leaves the container running, `--check`, `--assemble-only`, `--gesture`, `--side`, explicit asset paths, `--articulation`, `--config`, `--search-dir` | `demo_robot_omnihand.sh` |
| Asset discovery by file name (complete model / Pro hands per side / G2 robot; non-Pro OmniHand files reported and ignored), USD preferred over URDF, explicit paths win, problems listed; config file with units, wrist links, offsets, articulation mode | `gestures_core/assets.py`, `configs/robot_omnihand.json` |
| Assembly in a new stage (USD + UsdPhysics only): reference robot + hands, deactivate gripper bodies downstream of `arm_{l,r}_end_link` in the joint graph (+ name fallback), place hands at wrist × offset, fixed joint wrist → hand base with computed local frames, disable hand world root joints, single articulation (hand roots removed) or multi (`excludeFromArticulation`), wrist/hand-base collision pair filtered; static checks; recalibration without physics; `VISUAL ASSEMBLY ONLY — PHYSICS NOT VERIFIED` status when a hand has no bodies | `gestures_core/assembly.py` |
| App: discovery → (complete model or) assembly → reports → USD export (default prim set, inputs never overwritten) → physics with active articulation, all DOFs hold their start pose → four parts (left/right arm, left/right hand) on the existing controller; attachment verification (wrist–hand distance drift); full / left / right cameras; omni.ui panel with separate LEFT/RIGHT arm and OmniHand sections; UDP commands on port 47121 | `robot_omnihand_app.py` |
| Multi-articulation joint ids: `<articulation root>|<joint>` when a name occurs twice | `gestures_core/multirig.py`, `model.split()` |
| Side-aware controller (`part(kind, side)`, `play(..., side=)`, set / capture / keyframes / test per side); old calls unchanged | `gestures_core/controller.py` |
| Combined gestures referencing existing gesture files only | `gestures_core/combo.py`, `gestures/combo/*.json` (6) |
| Tutorial, README / GESTURE_TUTORIAL links | `ROBOT_OMNIHAND_TUTORIAL.md`, `README.md`, `GESTURE_TUTORIAL.md` |

Unchanged: `demo_gestures.sh`, `gesture_app.py`, gesture files in `hand/` and `robot/`, everything in `g2-shirt-color/`.

## 2. Assembly strategy and sources

- Robot Assembler (Isaac Sim 5.1 docs, `robot_setup/assemble_robots.html`): "combine two USD assets together by a
  physically simulated fixed joint"; its Python comment: remove the attached robot's Articulation Root and "disable the
  root joint that attaches robot to the world". Menu **Tools > Robotics > Asset Editors > Robot Assembler**. Our
  `single` mode does the same in USD (the Robot Assembler Python API itself is not used: its method names differ
  between the docs' snippet and API list).
- PhysX articulations docs: articulation joints do not form closed loops; a joint marked excluded from the articulation
  can "connect two articulations to each other using a fixed joint" → our `multi` mode.
- OpenUSD UsdPhysics: joint `body0/body1`, `localPos0/localRot0` (body0 frame), `localPos1/localRot1`,
  `excludeFromArticulation`; nested RigidBodyAPI "creates a separate rigid body" → hands are not parented under robot
  links but connected by joints.
- Official G2 description (`genie_sim_robot_model` fb6de33): grippers attach to `arm_l_end_link` / `arm_r_end_link`
  (fixed to `arm_*_link7`, origin 0.095 m, rpy π −π/2 0) with mount rpy `0 0 π/2` → default hand rotation `[0, 0, 90]°`,
  marked **experimental**.
- API names used in Isaac Sim code that were NOT confirmed in docs: `SingleXFormPrim.get_world_pose` (only for the
  attachment check; falls back to USD), `omni.kit.viewport.utility` camera switch / capture, URDF import commands.

## 3. Tests

| Suite | Result |
|---|---|
| `g2-gestures` project venv (`python -m pytest`) | **36 passed, 2 skipped** (the 2 need `pxr`) |
| `g2-gestures` OpenUSD (usd-core 0.26.11): `test_assembly.py`, `test_urdf_usd_launcher.py` | **11 passed** |
| `g2-shirt-color` regression | **129 passed, 1 skipped** |
| `py_compile` of `robot_omnihand_app.py` and new modules | OK |
| `bash -n` + argument tests of `demo_robot_omnihand.sh` | OK |

New tests: file-name classification, discovery / pick / resolve (missing files), config validation and overrides,
transform helpers (rpy, offset, relative pose), assembly in single and multi mode on synthetic G2 + hand USD (gripper
bodies/joints deactivated, world joints disabled, hand base pose = wrist × offset, joint frames consistent, one vs three
articulation roots, original file unchanged, L_/R_ joints distinct), export keeps references, missing wrist,
visual-only hand, missing robot, recalibration, duplicate joint names across articulations, four-part control with
mirrored left hand, arm motion while holding finger pose and vice versa, right-only arm gestures refused on the left,
left-arm capture, combos (valid ones, `combo_raise_both_open` refused with the capture hint, `combo_home` reset),
launcher arguments.

## 4. Remaining lab-only tests

1. `--check`: are left/right OmniHand Pro files found? `ASSEMBLY STATUS`? one articulation root?
2. `--assemble-only`: hands visible on the wrists, orientation; calibrate and save the config.
3. Physics: robot stable; `verify` after moving each arm; finger sliders; `test hand right|left`, `test arm right|left`.
4. Gestures per side, `both`, combos; arm motion with held finger pose.
5. Export reload with `--complete-asset`.

## 5. Known blockers / risks

- Real asset layout unknown: wrist link names (`arm_*_end_link` assumed from the official URDF), hand base body,
  whether the URDF-converted G2 keeps those names, instance proxies blocking deactivation.
- Default mount rotation is a guess from the gripper mount; the hand frame of OmniHand Pro (fingers along +Z of
  `base_link`) may need 90°/180° corrections.
- Removing hand articulation roots and adding a fixed joint is the documented Robot Assembler approach, but PhysX
  behaviour with the real assets (mass ratios, drive gains of tiny finger joints, gravity) is untested.
- Arm joint roles and directions are not documented; arm gestures are right-arm only and experimental; no left-arm
  gesture exists (`combo_raise_both_open` needs a captured one).
- Official OmniHand presets are still not extracted (see `2026-12-14-g2-gestures.md`).

## 6. Commands

```bash
cd ~/Agibot-G2 && git fetch origin && git checkout feature/isaac-sim-llama-integration && git pull --ff-only
bash g2-gestures/demo_robot_omnihand.sh --check
bash g2-gestures/demo_robot_omnihand.sh --assemble-only
bash g2-gestures/demo_robot_omnihand.sh
bash g2-gestures/demo_robot_omnihand.sh --gesture peace --side both
bash g2-gestures/demo_robot_omnihand.sh --gesture arm_wave
bash g2-gestures/demo_robot_omnihand.sh --robot-asset /geniesim_assets/robot/G2_omnipicker/robot_fix.usda \
  --left-hand-asset /path/omnihand_pro_left.usd --right-hand-asset /path/omnihand_pro_right.usd
# second container shell (cd /workspace/g2gestures):
G2G_PORT=47121 python3 gesture_cli.py verify
G2G_PORT=47121 python3 gesture_cli.py combo combo_raise_right_peace
```

## 7. Git

On `feature/isaac-sim-llama-integration`, pushed to origin; `main` untouched; no pull request:

- `5e9b320` g2-gestures: G2 + two OmniHand Pro 2025 assembly core (+ tests)
- `cd3469e` g2-gestures: robot_omnihand_app.py, demo_robot_omnihand.sh, tutorial, report
- a final commit adding these hashes
