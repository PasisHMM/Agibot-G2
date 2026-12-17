# Lab plan, Friday 2026-12-18: head camera exposure, depth background cut, color calibration

**For:** Claude Code on the lab PC (`sf@Precision-5860-Tower`), working with the team member who is in the lab.
**Written:** 2026-12-17 on the laptop, after the first real-robot runs (2026-12-16).

## 0. Read first

1. `docs/LAB_PC_SYSTEM_MAP.md`: the machines, containers and paths on this PC.
2. `g2-shirt-color/lab_g2/G2 Robot Connect to the PC and run the YOLO Shirt Color Demo.md`: guide v2 and `g2_demo.sh`.
3. `g2-shirt-color/lab_g2/results/2026-12-16/README.md`: what happened on the robot on Wednesday.
4. `g2-shirt-color/docs/reports/2026-12-16-lab-push-review.md`, section "Update 2026-12-17": the color results, 2 of 5 correct.

`git pull` in `~/Agibot-G2` first. This plan, and the backup code it refers to, is on `main` from 2026-12-17.

## 1. Rules (do not break these)

- **Never move the robot.** Do not call `MotionControl`, `joint_control_request`, `mode_switch`, `normal_navi`, `mc_example.py` or anything else that moves it. Reading cameras is the only robot action in this plan.
- **Do not delete or recreate the container `g2dev`.** The GDK and the packages are installed there.
- **Camera settings:**
  - Change them only with the team member's OK.
  - Before any change, write down the original value in the report.
  - **Put it back at the end of the session**, even if the new value is better. Exception: the team member explicitly says to keep it.
  - Prefer settings that only last while our program runs over editing configuration files on the robot. If a file on the robot must be edited, copy it to `<file>.bak_20261218` first.
- **Robot SSH:** the team member logs in. The password is never written into a file, a commit or a report. Commands on the robot are **read-only** unless the team member approves a specific change.
- **Privacy (the repository is public):**
  - Never commit pictures (`*_raw.png`, `*_trigger.jpg`, `*_depth.npy`).
  - Never commit people's names. In committed text use `person1`, `person2`, and so on.
  - Pictures and names stay on the lab PC, in `~/g2_lab_results/`.
- **Git:**
  - Commit small steps with a report in `g2-shirt-color/docs/reports/2026-12-18-lab-camera.md`.
  - Push only when the team member says so.
  - Never put credentials into git config or files.

## 2. Part A: baseline run (≈15 min)

1. Run the lab script as usual (guide v2, one-line command).
   - From 2026-12-17 the program saves for every answer:
     - an **unannotated** frame `<time>_raw.png`;
     - depth in meters `<time>_depth.npy`, if the robot sends depth.
   - Both go to `~/g2_code/Agibot-G2/g2-shirt-color/outputs/app/` inside `g2dev`. The `--save-raw` option is passed by `g2_demo.sh`.
2. 4–6 people, each answer with the real shirt color typed in (P8.6 / P10.2).
   - Mix the clothes: gray, black, beige, dark green, white, and one bright color.
   - Mix the light: in front of a window or bright wall, and with the light from behind the robot.
   - Write the light condition into the report next to each answer, with no names.
3. Keep `G2_results_<time>.tar.gz`. This is the **labeled set** for part C3.

## 3. Part B: what is the camera, and what can be set? (read-only, ≈30 min)

### B1. Through the GDK (in `g2dev`)

```bash
docker exec g2dev bash -c 'source ~/.cache/agibot/app/env.sh && python3 -u - <<"EOF"
import time, agibot_gdk as g
print("GDK", getattr(g, "__version__", "?"))
g.gdk_init(); c = g.Camera(); time.sleep(3)
print("Camera methods:", [m for m in dir(c) if not m.startswith("_")])
print("CameraType:", [t for t in dir(g.CameraType) if t.startswith("k")])
for t in ("kHeadColor", "kHeadDepth", "kHeadStereoLeft", "kHeadStereoRight"):
    ct = getattr(g.CameraType, t, None)
    if ct is None: continue
    for f in ("get_image_shape", "get_image_fps", "get_image_latency"):
        try: print(t, f, getattr(c, f)(ct))
        except Exception as e: print(t, f, "ERR", e)
c.close_camera(); g.gdk_release()
EOF'
```

Record in the report:
- every method name containing `exposure`, `gain`, `white`, `balance`, `auto`, `param`, `set_`;
- the color and depth shape and fps.

The 2026-12-16 runs show color 640×400 JPEG.

### B2. On the robot (team member opens the SSH session)

Read-only discovery:
```bash
lsusb | grep -i -E "intel|realsense|8086"; ls -l /dev/video* 2>/dev/null
command -v rs-enumerate-devices && rs-enumerate-devices -s
v4l2-ctl --list-devices 2>/dev/null
ps aux | grep -i -E "camera|realsense|gdk" | grep -v grep
grep -ril -E "realsense|exposure|white_balance" /home/agi/app/config 2>/dev/null | head -20
ros2 node list 2>/dev/null | grep -i camera; ros2 param list 2>/dev/null | grep -i -E "exposure|white|gain" | head
```

These answer:
- **which camera model** is in the head;
- **which process** owns it;
- **where** its resolution, exposure and auto-exposure are configured.

Write the answers into the report. Do not change anything yet.

### B3. Ask Yunzhao (if he is there) or note the answers for him

1. Which RealSense model is in the G2 head?
2. Can resolution, auto-exposure, exposure, gain and white balance be changed? With which API, ROS parameter or config file? Does it affect other robot functions?
3. Are color and depth aligned (same viewpoint and size)? If not, where are the intrinsics and extrinsics?

## 4. Part C: exposure

### C1. Camera setting (preferred, only if B shows a supported way)

- Start with **auto-exposure ROI / priority, or exposure compensation**, if available. A fixed manual exposure breaks when the light changes.
- Procedure:
  1. Record the original value.
  2. Change it.
  3. Repeat part A with the same people, clothes and light.
  4. Compare.
  5. **Restore the original value.**
- Compare the mean torso RGB (`results.jsonl` → `persons[].mean_rgb`) and the correct/total count.

### C2. Software backup (already in the code, for when the camera cannot be set)

**Why:** on 2026-12-16 the existing frame-wide correction (`filters.exposure_norm`) stayed at gain **1.0** in every answer. The background was bright, so the whole frame looked well exposed, while the people in front were dark. Torso RGB was ~48 for a gray shirt, so the robot said "black".

**What was added on 2026-12-17:**
- `filters.exposure_ref: face`. The exposure gain is taken from each person's own **face**: the median brightness around YOLO's nose/eye/ear keypoints, raised to `face_target_v` (150), capped at `face_max_gain` (2.5), never darkening.
- If the face is not visible (person turned away), there is no correction for that person.
- The gain is stored as `persons[].exposure_gain`.
- Profile: `configs/robot_face_exposure.yaml`.
- The default is still `exposure_ref: frame`. Nothing changes unless the profile is used.

Run with the profile:
```bash
G2_APP_CONFIG=configs/robot_face_exposure.yaml bash <(curl -fsSL https://raw.githubusercontent.com/PasisHMM/Agibot-G2/main/g2-shirt-color/lab_g2/g2_demo.sh)
```

**Known risk:** skin brightness differs between people. A dark face in good light gets a gain of up to 2.5, which could turn a black shirt gray. The unit tests cover typical cases (black stays black for a light and a darker face in normal light), but **only the labeled robot pictures decide**. Check C3 for both light and darker skin tones, and lower `face_max_gain` or raise `face_target_v` if black shirts turn gray.

### C3. Decide with the labeled pictures (offline, on the lab PC)

1. Collect pairs (`<time>_raw.png`, real color) from part A, joining `results.jsonl` `time` with the `colors_*.csv` rows. Times in `results.jsonl` are UTC, the CSV uses the lab clock (CET).
2. Write a small script `g2-shirt-color/scripts/eval_robot_labels.py`. It runs `ShirtColorYOLO` on each raw frame with the default config and then with `configs/robot_face_exposure.yaml`, and prints a confusion table.
   - The script and the **counts** may be committed.
   - The pictures and names may not.
3. For a single wrong case, `scripts/color_diagnostics.py <raw.png> --config ...` shows the torso mask, the HSV histograms and the votes.
4. Keep the face profile only if it is better and does not turn black into gray. If thresholds need tuning (`color.v_black`, `brown`/`beige` ranges), put them in a **robot profile YAML**, not in `default.yaml`. The simulation keeps its tuned defaults.

## 5. Part D: depth to cut out the background

**Goal:** use only torso pixels that are at the person's depth. Wall, window and other people behind them are dropped. This makes the color cleaner, especially at the torso edges and between the arms.

### D1. Check what depth really is

- Run the B1 script for shape and fps.
- Load one `<time>_depth.npy` together with its `<time>_raw.png` and check:
  - **units:** values are meters, because the adapter converts millimeters; the person should read about 1–2 m;
  - **holes:** zeros or NaN;
  - **alignment:** draw depth edges (e.g. `cv2.Canny` on depth) over the color picture. Does the person's outline match?
- **Caution:** `pipeline.py` simply resizes depth to the color size (nearest neighbour). That is only right if depth is already aligned to color (same viewpoint and field of view). The GDK docs say color and depth are **not time-synchronized**. On a moving person the outline will lag a little, so use a margin.

### D2. Implement (only if D1 shows usable alignment)

In `ShirtColorYOLO.analyze_detections`, where `dvals` and `dist` are computed:
- Keep torso pixels with `|depth - dist| <= depth.mask_tolerance_m` (start at 0.35 m). Pixels with no depth (0/NaN) are kept.
- Use the depth mask only if it keeps at least `max(min_pixels, 50 %)` of the torso pixels. Otherwise fall back to the plain mask, as `exclude_arms` does.
- Add config `depth.background_mask: false` (default off) and `depth.mask_tolerance_m: 0.35`. Turn it on in the robot profile only.
- Record `persons[].depth_masked_px`.
- Add unit tests, like `tests/test_color_robust.py`: a synthetic frame with a bright background inside the torso polygon at 3 m and the person at 1.2 m. Masked, the color is the shirt; unmasked, it is the mix.

If depth is **not** aligned, write that in the report with the overlay numbers and stop. Alignment then needs the intrinsics and extrinsics (question B3.3).

### D3. Evaluate

Same as C3: the labeled raw pictures, with and without `depth.background_mask`.

## 6. End of session checklist

- [ ] All camera settings restored, or the team member explicitly said to keep a value; the value is written in the report.
- [ ] No pictures, names or credentials staged: `git status`, `git diff --cached --stat`.
- [ ] `pytest -q` in `g2-shirt-color` passes. Run it in the laptop-equivalent environment or the `geniesim3` container, as the system map says.
- [ ] Report `g2-shirt-color/docs/reports/2026-12-18-lab-camera.md` covers:
  - the camera model and settable parameters (B);
  - what was changed and restored (C1);
  - the C3 and D3 confusion counts;
  - open questions for Yunzhao and AgiBot.
- [ ] `G2_results_<time>.tar.gz` archives kept in `~/g2_lab_results/`.
