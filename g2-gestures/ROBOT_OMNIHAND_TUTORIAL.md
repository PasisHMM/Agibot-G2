# AGIBOT G2 with two OmniHand Pro 2025 hands — Isaac Sim lab tutorial

Simulation only (Isaac Sim 5.1, container `geniesim3`). No YOLO, Llama, Ollama, ROS 2, GDK or physical robot.
Independent of `demo_gestures.sh` (standalone hand / standard G2) and of `g2-shirt-color/`.

**Test status (2026-12-14):** the assembly was tested only with real OpenUSD on **synthetic** robot and hand files
(gripper removal, hand placement, fixed-joint frames, one vs. separate articulations, export). Discovery, configuration,
left/right control, combined gestures and the launcher arguments were tested offline. **Nothing ran in Isaac Sim yet**:
whether the real G2 and OmniHand assets assemble, render, stay attached and move is the lab test. The default hand mount
offsets are **experimental**.

| Label | Where | Folder |
|---|---|---|
| **HOST** | normal terminal on the lab PC | `~/Agibot-G2` |
| **CONTAINER** | `geniesim docker5.1 into` | `/workspace/g2gestures` (copy made by the launcher; results in `outputs/`) |

## 1. Update the repository (HOST)

```bash
cd ~/Agibot-G2
git status -sb                                  # commit or stash local changes first
git fetch origin && git checkout feature/isaac-sim-llama-integration && git pull --ff-only
```

## 2. Check the Genie Sim container (HOST)

```bash
docker ps --format '{{.Names}}'                 # geniesim3 = running
```

The launcher starts it with the `geniesim` CLI if it is not running, and **never restarts** a running container. If
it runs without a window (no DISPLAY), the demo runs headless; for the GUI stop the container yourself when nothing
else uses it (`bash g2-shirt-color/sim/lab_stop.sh`) and rerun.

## 3. Find the downloaded OmniHand assets

```bash
bash g2-gestures/demo_robot_omnihand.sh --check
```

The first lines list what the file search found (`/geniesim_assets`, `/workspace`, `/isaac-sim/assets`,
`g2-gestures/assets/`): complete G2+OmniHand models, left / right OmniHand Pro files (USD preferred over URDF), G2
robots, and ignored non-Pro OmniHand files (never used as a substitute). More folders: `--search-dir /path` (repeat).
If the hands are elsewhere, pass them explicitly:

```bash
bash g2-gestures/demo_robot_omnihand.sh --check \
  --left-hand-asset /path/omnihand_pro_left.usd --right-hand-asset /path/omnihand_pro_right.usd \
  --robot-asset /geniesim_assets/robot/G2_omnipicker/robot_fix.usda
```

No hand files at all: `bash g2-gestures/demo_gestures.sh --get-assets` (official URDF from GitHub, internet).

## 4. Asset-discovery diagnostic

`--check` builds the assembly headless, runs the static checks, saves the USD and stops — no motion. Reports in
`outputs/robot_omnihand_<time>/`:

| File | Content |
|---|---|
| `assets.json` | everything found, the selected files and why (config / discovered), problems |
| `assembly.json` | wrist links, removed gripper prims and joints, hand base bodies, attachment joints and their frames, status |
| `inspection.json` | articulation roots, bodies, every joint (type, axis, limits, drive, mimic) and the matched OmniHand / arm joints |
| `g2_omnihand_pro.usda` | the assembled stage |
| `app.log`, `console.log` | full log |

Key line: `ASSEMBLY STATUS: ASSEMBLED — PHYSICS NOT YET VERIFIED IN THE SIMULATOR` (both hands attached by fixed
joints), `VISUAL ASSEMBLY ONLY — PHYSICS NOT VERIFIED` (a hand has no rigid bodies: placed only visually), `INCOMPLETE`
or `FAILED: ...` (reason in the lines above). If a complete G2+OmniHand model was found, it is used unchanged
(`COMPLETE MODEL LOADED (no assembly)`).

## 5. Launch the complete G2 + OmniHand simulation (HOST)

```bash
bash g2-gestures/demo_robot_omnihand.sh                       # GUI, physics, control panel
bash g2-gestures/demo_robot_omnihand.sh --assemble-only       # GUI, no physics (look / calibrate first)
bash g2-gestures/demo_robot_omnihand.sh --gesture peace --side right
bash g2-gestures/demo_robot_omnihand.sh --gesture arm_wave
bash g2-gestures/demo_robot_omnihand.sh --articulation multi  # fallback: hands as separate articulations
```

How it is built (`gestures_core/assembly.py`, same idea as Isaac Sim's Robot Assembler — "combine two USD assets
together by a physically simulated fixed joint"): the robot and hands are referenced in a **new** stage; the OmniPicker
bodies after `arm_l_end_link` / `arm_r_end_link` are deactivated there (original files untouched); each hand is placed at
the wrist with the configured offset and attached by a **fixed joint** (wrist link ↔ hand base link); with the default
`single` articulation the hands' articulation roots are removed and their world root joints disabled, so robot and hands
form one articulation; collisions are filtered only between the wrist link and the hand base. Robot physics stays
active (no payload is unloaded). Every joint holds its start position until you move it.

Alternative without our script: **Tools > Robotics > Asset Editors > Robot Assembler** (Begin Assembly, Assemble and
Simulate, End Simulation and Finish).

## 6. Are both hands attached correctly?

1. The default view shows the whole robot (camera `/World/G2O_Cam_Full`). Buttons **View left** / **View right** /
   **View full** in the panel switch cameras; or the viewport camera menu → **Cameras** → `G2O_Cam_Left` /
   `G2O_Cam_Right` / `G2O_Cam_Full`.
2. Look: palms on the wrist flanges, fingers pointing away from the forearm, thumbs on the correct side, no gripper left.
3. Physics: move an arm (section 8) and press **Verify attachment** (`G2G_PORT=47121 python3 gesture_cli.py verify`):
   `attached (drift < 5 mm)` per side, or `DETACHING / FLOATING`.
4. Stage panel: `/World/Assembly/left_hand_attach` and `right_hand_attach` are the fixed joints (body0 = wrist link,
   body1 = hand base). Select a prim and press **F** to frame it.

## 7. Adjust the hand mounting offset

Edit `g2-gestures/configs/robot_omnihand.json` (HOST; copied into the container on the next start):
`hands.left.translation` [m] and `hands.left.rotation_rpy_deg` [deg, roll-pitch-yaw about the wrist link's fixed
X, then Y, then Z]; same for `right`. Default rotation `[0, 0, 90]` = the official G2 gripper mount, **experimental** for
OmniHand. Live calibration **without physics** (CONTAINER, second shell, `cd /workspace/g2gestures`):

```bash
# start: bash g2-gestures/demo_robot_omnihand.sh --assemble-only   (HOST)
G2G_PORT=47121 python3 gesture_cli.py calib right 0 0 0.01 0 0 90     # side tx ty tz roll pitch yaw
G2G_PORT=47121 python3 gesture_cli.py calib left 0 0 0.01 0 0 -90
G2G_PORT=47121 python3 gesture_cli.py save_config configs/robot_omnihand_lab.json
G2G_PORT=47121 python3 gesture_cli.py save_usd outputs/g2_omnihand_calibrated.usda
```

Then use it: `bash g2-gestures/demo_robot_omnihand.sh --config configs/robot_omnihand_lab.json` (copy the file back to
the repository to keep it). Attachments are never moved while physics runs.

## 8. Control each arm and wrist

Panel sections **LEFT arm**, **LEFT OmniHand**, **RIGHT arm**, **RIGHT OmniHand**: one slider per joint (limits from the
loaded articulation), text `measured / target`. Arm joints are the official `idx21…27_arm_l_joint1…7` and
`idx61…67_arm_r_joint1…7`; joints 6–7 are probably the wrist, 4 the elbow — **roles and directions are not documented**,
so check each slider. Commands:

```bash
G2G_PORT=47121 python3 gesture_cli.py set arm right arm_joint4 -0.8
G2G_PORT=47121 python3 gesture_cli.py set arm left arm_joint6 0.3
```

## 9. Control individual fingers

```bash
G2G_PORT=47121 python3 gesture_cli.py set hand right index_mcp 1.0
G2G_PORT=47121 python3 gesture_cli.py set hand left thumb_roll -0.4      # left thumb roll is negative (mirrored hand)
```

12 active joints per hand; the 7 passive ones follow their mimic multipliers.

## 10. Left-hand and right-hand gestures

Panel: gesture drop-down + side (right / left / both) + **Play**. Or:

```bash
G2G_PORT=47121 python3 gesture_cli.py play peace left
G2G_PORT=47121 python3 gesture_cli.py play fist both
G2G_PORT=47121 python3 gesture_cli.py stop
G2G_PORT=47121 python3 gesture_cli.py reset
```

Hand gestures are mirrored automatically for the left hand. Arm gestures exist for the **right arm only** (no verified
left-arm values).

## 11. Combined arm + finger gestures

```bash
G2G_PORT=47121 python3 gesture_cli.py list                     # combos with "ok" or the reason they cannot play
G2G_PORT=47121 python3 gesture_cli.py combo combo_raise_right_open
G2G_PORT=47121 python3 gesture_cli.py combo combo_raise_right_peace
G2G_PORT=47121 python3 gesture_cli.py combo combo_wave_open
G2G_PORT=47121 python3 gesture_cli.py combo combo_point_right
G2G_PORT=47121 python3 gesture_cli.py combo combo_home
```

`combo_raise_both_open` needs a left-arm gesture `arm_raise_hand_left`: raise the left arm with its sliders, then
`G2G_PORT=47121 python3 gesture_cli.py capture arm_raise_hand_left arm left`. All combos are experimental.
An arm gesture keeps the current finger pose and vice versa.

## 12. Custom poses and sequences

```bash
G2G_PORT=47121 python3 gesture_cli.py capture my_hand_pose hand right     # measured pose -> gestures/custom/
G2G_PORT=47121 python3 gesture_cli.py key add arm right                   # repeat for each keyframe
G2G_PORT=47121 python3 gesture_cli.py key play 1.0 arm right              # preview
G2G_PORT=47121 python3 gesture_cli.py key save my_arm_seq 1.0 arm right
G2G_PORT=47121 python3 gesture_cli.py play my_arm_seq right
```

Panel: name field + part selector + **Save pose**, **Add keyframe**, **Preview**, **Save seq**. Saved files are in
`<Genie Sim folder>/g2gestures/gestures/custom/` (never overwritten by the launcher); copy them to the repository.

## 13. Physics Inspector

**Tools > Physics > Physics Inspector** shows the articulation's joints. The Isaac Sim docs warn that it "partially
initializes omni.physx" so simulations may misbehave while it is open: use it with `--assemble-only` or to read values,
then close it. For moving joints during physics use the panel sliders.
Articulation hierarchy: Stage panel → `/World/G2` (robot, articulation root in single mode), `/World/OmniHand_Left|Right`,
`/World/Assembly/*_hand_attach`. `inspection.json` lists every joint with limits and drives.

## 14. Save the combined USD

Saved automatically as `outputs/robot_omnihand_<time>/g2_omnihand_pro.usda`; again any time with
`G2G_PORT=47121 python3 gesture_cli.py save_usd outputs/robot_omnihand/g2_omnihand_pro.usda`. It **references** the
original G2 and OmniHand files by path (they must stay where they are; copy them along to use the file elsewhere);
hands imported from URDF are stored inside it. Input files are never overwritten.
To reuse: `bash g2-gestures/demo_robot_omnihand.sh --complete-asset /workspace/g2gestures/outputs/.../g2_omnihand_pro.usda`.

## 15. Troubleshooting

| Problem | Check / action |
|---|---|
| `ASSET PROBLEM: ... not found` | section 3; explicit `--left-hand-asset` / `--right-hand-asset`; standalone demos still work |
| only URDF hands | used automatically (imported with the Isaac Sim URDF importer); if the import command is missing: **File > Import** in the GUI, save USD, pass it |
| `FAILED: wrist link not found` | `inspection.json` → bodies; set `hands.<side>.wrist_link` in the config to the link prim path |
| `expected 1 articulation root in single mode` | a hand root was not removed; try `--articulation multi` |
| wrong hand orientation | `--assemble-only` + `calib` (section 7); typical fixes are 90° / 180° about Z or X |
| hands float / `DETACHING` | `assembly.json` attach joint body0/body1; instance-proxy warnings; try `--articulation multi` |
| fingers do not move | `G2G_PORT=47121 python3 gesture_cli.py test hand right` → `joint_test.json` (`not_responding`); drives in `inspection.json` |
| `duplicate joint names` | handled with `<articulation>|<joint>` ids (multi mode); check `joint_map.json` |
| mimic problems | `inspection.json` findings; `--passive coupled` is applied automatically when the asset has no mimic |
| robot shakes / collapses | the start pose is held on all joints; reduce `--speed`; report the log |
| `gripper prim still active` | the gripper is not downstream of the wrist in the joint graph: set `gripper_name_regex` in the config |

## 16. Stop and go back to the YOLO demo

Ctrl+C in the demo terminal (or close the Isaac Sim window). The container keeps running. Then
`bash ~/Agibot-G2/g2-shirt-color/sim/demo_full.sh --scene basic`. Do not run both simulations at the same time (two
Isaac Sim instances; GPU memory not measured).

## All launcher options

`--check`, `--assemble-only`, `--gesture NAME`, `--side right|left|both`, `--robot-asset PATH`, `--left-hand-asset PATH`,
`--right-hand-asset PATH`, `--complete-asset PATH`, `--config FILE`, `--articulation single|multi`, `--search-dir DIR`,
`--no-discovery`, `--speed X`, `--headless`, `--no-ui`, `--exit-after S`, `--container NAME`. Commands port: 47121
(`G2G_PORT=47121 python3 gesture_cli.py …`; the standalone gesture app uses 47120).
