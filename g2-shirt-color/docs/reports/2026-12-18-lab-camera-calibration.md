# Lab: head camera calibration (2026-12-18)

Guide: `docs/LAB_REALSENSE_CALIBRATION.md` (commit `575daa6`). Lab PC `Precision-5860-Tower`, run by Claude Code with
the team member. **The robot did not move**: no robot program ran (g2_app stopped first), the robot was not driven.
Pictures and depth files stay on the lab PC in `~/g2_lab_results/calibration_2026-12-18/`. Scripts used:
`g2-shirt-color/lab_g2/results/2026-12-18/calibration/`.

**Summary: the camera needs no correction.** Depth is accurate (within ±0.4 % up to 2.5 m), depth is already aligned
to color, and the picture at the demo spot is well exposed with no color cast. The current default color settings
are the best of seven tried.

## Section 2: which camera

- **Orbbec Gemini 335Lg**, firmware 1.7.00, device `head_color` in the robot's version log
  (`http://10.42.1.101:8849/robot_version.INFO`). **Not an Intel RealSense: section 5 does not apply.**
- No Intel or Orbbec camera is plugged into the lab PC by USB (`lsusb`).
- **Factory calibration of our own camera** read from the robot through GDK 4.2.5 (read-only,
  `calibration/read_camera_calibration.py`); no robot SSH needed. Close to the guide's reference unit:

| | ours (robot) | reference (partner demo) | difference |
|---|---|---|---|
| color fx, fy | 306.37, 306.43 | 304.33, 304.19 | +0.7 % |
| color cx, cy | 322.00, 198.71 | 321.00, 199.25 | 1.0 / 0.5 px |
| color k1, k2, p1, p2, k3 | -0.02926, 0.03153, -0.00018, 0.00005, -0.01076 | -0.02988, 0.03333, -0.00085, 0.00023, -0.01135 | small |
| depth fx = fy | 310.55 | 309.91 | +0.2 % |
| depth cx, cy | 317.75, 200.0 | 314.5, 200.5 | 3.3 / 0.5 px |
| depth -> color | 23.81 mm sideways, rotation ≈ 0.2° | 23.8 mm | same |

Full-resolution values (`high_intrinsic`) are exactly 2×. `perception.fx: 304.3` in the code is 0.7 % off ours:
irrelevant for the bearing angle; may be set to 306.4.

## Section 3: setup

- GDK `agibot_gdk 4.2.5`; color `(400, 640, 3)`, depth `(400, 640)` float32 meters, 88–93 % valid pixels.
- **Guide bug fixed:** `cc` sourced `env.sh` with the script's arguments, and `env.sh` takes `$1` as the GDK folder
  -> `No module named 'agibot_gdk'`. Now `source env.sh ""`.
- `camera_check.py` constants replaced with our camera's values (reference copy kept in `g2dev:/root/camera_check_reference.py`).
- GDK 4.2.5 camera API: `close_camera, get_camera_intrinsic, get_image_fps, get_image_latency, get_image_shape,
  get_latest_image, get_nearest_image, set_dev_camera_config`. **No exposure / gain / white-balance function.**
  `set_dev_camera_config(cam_conf_path)` exists (file format unknown): **not called**, question for AgiBot.

## 4.1 Distance: OK, no correction

No board was available; the team member stood at **1.5 m measured on the floor from the front of the robot's base**.

- Camera depth on the shirt: 1.69–1.74 m over 20 frames (99.7 % valid). The 0.24 m difference is the tape start,
  not the camera: from the robot TF (`head_link3` + `kHeadRGBDToHeadLink3`) the camera is at x = 0.043 m,
  height 1.650 m, looking 23.1° down; the shirt is at x = 1.755 m in front of `base_link`, so the base front is
  ≈ 0.25 m ahead of the robot centre (front lidar at x = 0.167 m).
- **Depth scale checked on the floor** (`calibration/floor_depth_check.py`): every depth pixel of the free floor,
  20 frames, converted with the robot's camera pose and our color intrinsics; correct depth puts the floor at 0.

| floor distance from the robot | floor comes out at | depth error | guide target |
|---|---|---|---|
| 1.4–1.6 m | -7 mm | +0.4 % | ±2 % ✓ |
| 1.9–2.1 m | +7 mm | -0.4 % | ±2 % ✓ |
| 2.4–2.6 m | +2 mm | -0.1 % | – |
| 2.9–3.1 m | +26 mm | -1.6 % | ±3 % ✓ |
| 3.4–3.6 m | +28 mm | -1.7 % | – |

  1.0 m not measured (the nearest floor in view is ≈ 1.3 m). The small growth with distance may be a 0.5° head-angle
  error rather than depth. **No correction for `decode_depth_m()`.**
- **Wave gate:** `distance_m` is the camera's straight-line depth to the torso. 1.5 m there ≈ 1.45 m on the floor
  from the robot centre ≈ 1.2 m from the base front. Arm reach ≈ 0.8 m from the shoulder: margin remains.

## 4.2 Lens geometry: skipped

Allowed by the guide: our factory values were read from the robot and 4.3 looks good. No chessboard printed.

## 4.3 Depth vs color: already aligned, keep the code

No box available; the person at 1.7 m against a background several meters behind was used instead.
`camera_check.py align` was not usable here (unshifted depth gave 36–73 edge pixels vs ≈ 500 for the shifted
versions, so the three numbers are not comparable). Direct measurement (`calibration/depth_color_shift.py`): per row,
the person's left/right edge in depth vs the nearest strong edge in color, 20 frames, ≈ 330 edges each:
**median shift 0 px (-0.2 px)**. Unaligned depth would be off by ≈ 4–8 px (23.8 mm offset at 1.7 m plus the 4 px
principal-point difference). **The robot delivers depth already registered to color**, so `pipeline.py` overlaying
it directly is right, and depth must be read with the **color** intrinsics.

## 4.4 Color and brightness: no change

**The wrong answer of 4.1 (14:53:19 UTC):** the robot chose the right person (green box, nearest, 1.57 m). The person
wore an **open red jacket over a gray shirt**; the torso region lies in the open middle, on the gray shirt, measured
(94, 96, 101). Not target selection, not calibration: a layered-clothing case (the garment code has an
`open_center` rule; it did not fire here).

**This spot** (team member's request: the robot cannot move, make the picture best from here): no gray card, so the
frames at 1.5 m and today's labelled pictures were used.
- Brightness: V median 139, 75th percentile 164–169 (program target 140, so its gain correctly stays 1.0), 99th
  percentile 195–202, **0 % clipped**.
- Color cast: frame R/G 0.99, B/G 1.04–1.05 (guide: 0.93–1.07 = no cast). The gray sweater measures (92, 94, 101),
  very slightly blue.
- **Settings compared** on 10 labelled pictures (5 from the 4.1 run with real colors, 5 frames of this spot, gray),
  same target person each time (`calibration/color_settings_compare.py`):

| setting | right base color | exact | note |
|---|---|---|---|
| **default (now)** | **9/10** | 8/10 | miss: open red jacket -> gray; "light brown" -> "brown" |
| no white balance | 9/10 | 8/10 | same answers |
| exposure target 120 / 160 / 180 | 9/10 | 8/10 | same: the frame is bright enough, gain stays 1.0 |
| `exposure_ref: face` (`configs/robot_face_exposure.yaml`) | 1/10 | 0/10 | gain 2.2–2.5 turns everything **white** |
| face + target 160 | 1/10 | 0/10 | same |

  **Keep `configs/default.yaml`. Do not use `robot_face_exposure.yaml` in this lab light.**
- Gray card per light and the fabric table were not done (no card, robot fixed in place).

## Section 5: not applicable

Not a RealSense; nothing was written to the camera.

## Not done

- 4.1 at 1.0 m; a flat board check (the floor check replaced it).
- 4.2 chessboard; 4.4 gray card in back light and side light; fabric table.
- Optional: `perception.fx` 304.3 -> 306.4 (0.7 %, bearing only).

## Questions for AgiBot

- `Camera.set_dev_camera_config(cam_conf_path)`: what file format, which keys (exposure, gain, white balance)?
  Does it write to the camera's flash?
- Confirm that `kHeadDepth` is registered to `kHeadColor` (measured here: yes) and that the color intrinsics apply to it.
- Is there a supported way to recalibrate the Gemini 335Lg inside the robot?
