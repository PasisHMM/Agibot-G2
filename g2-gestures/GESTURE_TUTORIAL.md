# OmniHand Pro 2025 (O12) and AGIBOT G2 gestures in Isaac Sim — lab tutorial

Complete G2 with two OmniHand Pro 2025 hands: see [ROBOT_OMNIHAND_TUTORIAL.md](ROBOT_OMNIHAND_TUTORIAL.md).

Independent of the shirt-color / YOLO / Llama demo (`g2-shirt-color/`). **Simulation only**: nothing here connects to
the physical G2 or a real OmniHand; no YOLO, Llama, GDK or ROS 2 is used.

**Test status (2026-12-14):** the gesture logic, file format, mirroring, interpolation, joint-test analysis, URDF/USD
inspection and the launcher were tested offline (synthetic data, real OpenUSD). **Nothing was run in Isaac Sim yet**:
URDF import, finger motion, the omni.ui window, the close-up camera, screenshots and robot mode are lab tests.
All built-in gestures are **experimental proposals** (see "Where the gesture values come from").

| Label | Where | Folder |
|---|---|---|
| **HOST** | normal terminal on the lab PC | `~/Agibot-G2` (repository, branch `feature/isaac-sim-llama-integration`) |
| **CONTAINER** | `geniesim docker5.1 into` | `/workspace/g2gestures` (copy made by the launcher) — or `/workspace/<path>/g2-gestures` if the repo lives in the Genie Sim folder |

---

## 1. Locate the OmniHand Pro 2025 asset

The official model is the ROS package **agilink_omnihand_pro_description** (Apache-2.0): `urdf/omnihand_pro_right.urdf`,
`urdf/omnihand_pro_left.urdf`, STL meshes, MuJoCo files. No official USD was found online. The lab may already have an
asset — search, do not guess (HOST or CONTAINER):

```bash
cd ~/Agibot-G2/g2-gestures
python3 inspect_joints.py --search /geniesim_assets /workspace ~/      # prints every candidate file
```

No usable file: download the official description once (HOST, needs internet):

```bash
cd ~/Agibot-G2
git pull --ff-only
bash g2-gestures/demo_gestures.sh --get-assets       # -> g2-gestures/assets/agilink_omnihand_pro_description/
```

Note: `*omnihand*` files without `pro` are the older OmniHand 2025 (O10), a different hand.

## 2. Open the hand in Isaac Sim (GUI, no script)

1. Start the container with a window and Isaac Sim (as you normally do with Genie Sim).
2. URDF: **File > Import**, choose `omnihand_pro_right.urdf` (Isaac Sim URDF importer). In the import options keep
   the base link **fixed** (the docs: "the base link will be fixed in place with a root_joint") and leave
   **Ignore Mimic** unticked (then "joints with the mimic tag will receive the PhysX Mimic API").
   The URDF uses `package://` mesh paths; if meshes are missing, use the copy with resolved paths that the launcher
   writes to `outputs/run_*/omnihand_pro_right_resolved.urdf`.
3. Save the stage as USD (File menu) if you want to reuse it: `bash demo_gestures.sh --asset that.usd`.

## 3. Physics Inspector (built-in, no custom script)

Menu: **Tools > Physics > Physics Inspector** (Isaac Sim 5.1 docs). It shows the articulation's joints and lets you
change them. The docs warn: "Since the Physics Inspector partially initializes omni.physx, it is expected for general
simulations to not behave properly" — use it to look at and set joints, then close it before running gestures.

## 4. Move individual finger joints

Easiest: the sliders in the **G2 Gestures (simulation)** window of our demo (section 5) — one slider per active joint,
limited to the real joint limits; the text next to it shows `measured / target` in radians.
Or by command (CONTAINER, second shell): `python3 gesture_cli.py set index_mcp 0.8`.

The 12 active joints (official order): `thumb_roll thumb_abad thumb_mcp thumb_pip index_abad index_mcp index_pip
middle_abad middle_mcp middle_pip ring_mcp pinky_mcp`. The 7 passive joints (`*_dip`, `ring_pip`, `pinky_pip`) follow
them (URDF mimic) and are never commanded on their own.

## 5. Launch the gesture demo

HOST (starts nothing else; the container `geniesim3` must be running):

```bash
cd ~/Agibot-G2
bash g2-gestures/demo_gestures.sh --check              # environment + asset inspection only
bash g2-gestures/demo_gestures.sh --hand right
bash g2-gestures/demo_gestures.sh --hand left
bash g2-gestures/demo_gestures.sh --hand right --gesture peace
bash g2-gestures/demo_gestures.sh --asset /path/to/omnihand_pro_right.usd
```

CONTAINER (same options): `cd /workspace/g2gestures && bash demo_gestures.sh --hand right`.

Expected lines: `URDF imported: articulation root ...` (or `USD referenced ... articulation roots: [...]`),
`base: added fixed joint ...` or `already fixed`, `19 DOFs: [...]` (12 active + 7 passive, or 12 if the importer
merged mimic joints), `controllable hand:right: 12 joints; missing none`, `N gestures: [...]`,
`UI window 'G2 Gestures (simulation)' ready`, `commands: udp 127.0.0.1:47120`. The view switches to a close-up
camera of the hand (if not: viewport camera menu → **Cameras** → `G2G_CloseCam`). The script steps the physics itself.

## 6. Select and play gestures

Window: choose in the drop-down, **Play**; **Stop** halts a sequence; **Reset** goes back to the open hand.
Commands (CONTAINER, second shell, `cd /workspace/g2gestures`):

```bash
python3 gesture_cli.py list
python3 gesture_cli.py play fist
python3 gesture_cli.py play finger_wave
python3 gesture_cli.py stop
python3 gesture_cli.py reset
python3 gesture_cli.py speed 0.3        # 30 % of the official velocity limits (default 50 %)
```

A gesture outside the loaded joint limits, or one needing joints the asset does not have, is refused with the reason.

## 7. Create a custom gesture

1. Move the joints with the sliders (or `gesture_cli.py set ...`).
2. Optional, Physics Inspector instead: tick **Freeze (Physics Inspector)** (or `gesture_cli.py freeze on`).
   While frozen our controller sends **no** targets, so it cannot overwrite what you set. Move the joints, then capture.
3. Untick Freeze afterwards (`freeze off`) — the controller then holds the captured pose.

## 8. Save a custom gesture

Type a name in the text field, **Save pose** — or `python3 gesture_cli.py capture my_pose "thumb and index touching"`.
It stores the **measured** joint positions (clamped to the limits) in `gestures/custom/my_pose.json`, in the right-hand
convention (a pose captured on the left hand is mirrored), so it plays on both hands. Names: letters, digits, `_`, `-`;
existing files are never overwritten.

## 9. Load and replay saved gestures

Saved gestures appear in `list` and in the drop-down after a restart (immediately for the session that saved them):
`python3 gesture_cli.py play my_pose`. Copy `gestures/custom/*.json` back into the repository to keep them
(the container copy is `<Genie Sim folder>/g2gestures/gestures/custom/`; the launcher never overwrites that folder).

## 10. Dynamic gestures with keyframes

1. Pose 1 → **Add keyframe** (`gesture_cli.py key add`).
2. Pose 2 → **Add keyframe**, and so on.
3. Duration per move in the number field (s) → **Preview** (`gesture_cli.py key play 1.0`).
4. **Save seq** (`gesture_cli.py key save my_seq 1.0`) → `gestures/custom/my_seq.json`; replay with `play my_seq`.
5. **Clear** (`key clear`) to start over.
Moves are smooth (smoothstep) and automatically slowed down so no joint exceeds the speed setting × its velocity limit.

## 11. Full G2 robot: shoulder, elbow, wrist

```bash
bash g2-gestures/demo_gestures.sh --mode robot          # default asset /geniesim_assets/robot/G2_omnipicker/robot_fix.usda
```

Facts from the official G2 description (`genie_sim_robot_model`): each arm has 7 revolute joints,
`idx61_arm_r_joint1 … idx67_arm_r_joint7` (right) and `idx21_arm_l_joint1 … idx27_arm_l_joint7` (left), with limits in
`models/g2_arm.json`. **Which joint is shoulder / elbow / wrist and the direction of motion are not documented** — the
robot gestures (`arm_neutral`, `arm_raise_hand`, `arm_wave`, `arm_handshake`, `arm_point`) are marked
`unverified_directions`. Check each joint with its slider first. The official G2 descriptions use OmniPicker /
SwiftPicker / Wuji grippers, **not OmniHand Pro 2025**: hand gestures are skipped on such a model (the log says so).
All other joints hold their start position; `--no-gravity` only if the robot sags. No locomotion.

## 12. Automated joint test

Only when you start it: window **Run joint test**, `python3 gesture_cli.py test`, or `--joint-test` at launch.
Each active joint moves by 25 % of its range towards the inside, waits until it settles (max 2.5 s), returns, and the
next joint follows. Results: `outputs/run_*/joint_test.json` and `.csv` — per joint commanded vs measured motion,
`not_responding`, unexpected motion of other joints, and whether passive joints followed their mimic multiplier.

## 13. Missing articulations / joints that do not move

| Symptom (log or `inspection.json`) | Meaning / action |
|---|---|
| `NO ArticulationRootAPI found` / `no articulation in this asset` | visual-only file: import the URDF (section 2) or use `--get-assets` |
| `no OmniHand Pro 2025 joints` | other hand or renamed joints: `python3 inspect_joints.py --asset FILE` lists the names |
| `active joints missing: [...]` | gestures using them are refused; others work |
| `revolute joint without a drive` | position targets cannot move it: add a drive in the importer (Drive Type) or the Physics Inspector |
| `passive joint without a mimic coupling` | the app drives it from the URDF multiplier (`--passive auto`, logged) |
| joint test `not_responding` | drive too weak / blocked by collision; check stiffness in the Physics Inspector |
| `limit check ...: runtime ... vs USD ...` | the loaded articulation's limits are used |
| `URDFCreateImportConfig not available` | import in the GUI (section 2), save USD, `--asset file.usd` |

## 14. Save results and screenshots

Every run: `outputs/run_<time>/` with `command.txt`, `console.log`, `app.log`, `inspection.json`, `gestures.jsonl`
(commanded vs measured at 10 Hz while moving), `joint_test.json/.csv`, screenshots (**Screenshot** button or
`gesture_cli.py screenshot`; if that fails, use the screen-capture tool). Pack: `tar czf gestures_results.tgz outputs/`.

## 15. Stop and go back to the YOLO demo

Ctrl+C in the demo terminal (or close the Isaac Sim window) stops only this app. Then, as before:
`bash ~/Agibot-G2/g2-shirt-color/sim/demo_full.sh --scene basic`. Running the gesture demo and the perception demo
**at the same time is not recommended**: two Isaac Sim instances may not fit in GPU memory (not measured). The launcher
warns if the perception simulation is running but never stops it. The UDP ports differ (47120 vs 47110).

---

## Where the gesture values come from

| Source | What |
|---|---|
| Official URDF `agilink_omnihand_pro_description` (commit 73e348e) | joint names, axes, limits, velocities, efforts, 7 mimic couplings (`models/omnihand_pro_2025.json`, rebuilt by `tools/build_model_from_urdf.py`) |
| Official SDK docs `agilink_omnihand_sdk` `API_PYTHON_O12.md` | joint I/O order 1–12, SDK limits (wider than the URDF for several joints; we use the intersection) |
| Official SDK solver presets `ALL_ZERO, PAPER, FIST, OK, PACK` (`API_KINEMATICS_PYTHON_O12.md`) | values are inside the compiled solver; **not extracted yet**. On a Linux x86_64 PC: install the SDK wheel and run `python3 tools/extract_official_presets.py` → `gestures/hand/official_*.json` |
| Forward kinematics of both official URDFs | left/right mirroring: left = right mirrored in Y; `thumb_roll`, `thumb_abad`, `index_abad`, `middle_abad` change sign, flexion joints keep it |
| **Experimental (proposed here)** | all files in `gestures/hand/` and `gestures/robot/` (values in `tools/make_gesture_files.py`); within the limits, not yet seen in simulation |
| Official G2 description `genie_sim_robot_model` (commit fb6de33) | G2 arm joint names and limits (`models/g2_arm.json`) |

## Quick reference

```bash
bash g2-gestures/demo_gestures.sh --get-assets                 # HOST, once
bash g2-gestures/demo_gestures.sh --check
bash g2-gestures/demo_gestures.sh --hand right
python3 gesture_cli.py play peace                               # CONTAINER, /workspace/g2gestures
python3 gesture_cli.py freeze on ; python3 gesture_cli.py capture my_pose ; python3 gesture_cli.py freeze off
python3 gesture_cli.py test
bash g2-gestures/demo_gestures.sh --mode robot
```
