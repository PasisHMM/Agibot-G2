# Friday lab plan + software exposure backup (2026-12-17)

## Why
The real-robot runs on 2026-12-16 got 2 of 5 recorded shirt colors right. Every mistake was on a dark torso: gray read as RGB ~48 → "black", and a beige jacket read as RGB ~72/63/54 → "dark brown".

`results.jsonl` shows `exposure_gain: 1.0` in **every** answer. The existing frame-wide exposure correction (`filters.exposure_norm`, from `4837199`) did nothing, because the bright background made the frame look well exposed.

My chat answer on 2026-12-17 ("the code corrects color cast but not exposure") was wrong: exposure correction exists. The real gap is that its reference is the whole frame.

## Changes
| File | Change |
|---|---|
| `g2_shirt_color/pipeline.py` | New `face_exposure_gain()`. The reference is the median V around the visible nose/eye/ear keypoints, in a patch of half-size 0.25 × shoulder width. Gain = `face_target_v / ref`, clipped to [1, `face_max_gain`]. It returns `None` with fewer than 2 face keypoints. Used per person when `filters.exposure_ref: face`, multiplied with the white-balance gains, and stored as `persons[].exposure_gain`. |
| `configs/default.yaml` | `exposure_ref: frame` (default, behaviour unchanged), `face_target_v: 150`, `face_max_gain: 2.5`. |
| `configs/robot_face_exposure.yaml` | Robot profile with `exposure_ref: face`. |
| `g2_app.py` | `--save-raw`: on every answer it also saves the unannotated frame `<time>_raw.png` and the depth `<time>_depth.npy` (meters). Needed for offline calibration, because `*_trigger.jpg` has boxes drawn on it. |
| `lab_g2/g2_demo.sh` | `run_app` passes `--save-raw`. New override `G2_APP_CONFIG=<yaml>` passes `--config` to the program. |
| `lab_g2/README.md` | Documents `G2_APP_CONFIG`. |
| `docs/plans/2026-12-18-lab-camera-plan.md` | Plan for Claude Code on the lab PC: rules, a baseline run with labels, camera discovery (GDK + SSH, read-only), the camera exposure setting (with restore), the software backup, depth background cut (check alignment first), and evaluation on labeled raw pictures. |
| `docs/reports/2026-12-16-lab-push-review.md` | Removed the people's names from the privacy note before pushing. |

## Validation
- `pytest -q` (laptop venv): **137 passed, 1 skipped** (was 131 + 2).
  - 5 new tests in `tests/test_color_robust.py`:
    - a backlit gray shirt with RGB (48, 50, 50) is "black" in frame mode and "gray" in face mode;
    - a black shirt stays black in face mode with a light face and with a darker face, both in normal light;
    - `face_exposure_gain` returns `None` without face keypoints, the capped gain for a dark face, and 1.0 for a bright face.
- `g2_app.py --source outputs/samples --mode on_demand --port 0 --save-raw` with a typed trigger wrote `*_raw.png`, `*_trigger.jpg` and `results.jsonl`. A folder source has no depth, so no `.npy`.
- `bash -n lab_g2/g2_demo.sh`: OK.
- **Not tested:** the face profile on real robot pictures. It stays **off by default** until the labeled pictures from Friday (plan C3) show it helps.

## Risks
- Skin brightness differs between people, so a darker face in good light gets more gain. `face_max_gain` 2.5 caps this. The tests show a black shirt stays black, but real pictures decide.
- Depth background cut (plan D) is **not implemented**. It is only specified, because the depth–color alignment of the G2 head camera is unknown.

## Git
- Committed on `main` on top of `eeac685`, together with the two local review-report commits. Pushed to `origin/main` at the user's request.
