# Lab test: `feature/packman-dialogue` (2026-12-18)

Test sheet: `docs/LAB_TEST_2026-12-18_packman-dialogue.md`. Lab PC `Precision-5860-Tower`, run by Claude Code.
Status: steps 1, 2, 3.1, 3.2, 3.7 (evidence) done. 3.3–3.6 and 4.x still open (they need a real terminal, the team member, and for 4.x the robot).

## 1. Branch

- Host: `feature/packman-dialogue` at `b94cd10` (= `f32b623` + the test sheet). `git pull --ff-only`: already up to date.
- The working tree was not clean before checkout: uncommitted g2-gestures viewer fixes (`gesture_app.py`, `gestures_core/isaac_rig.py`: default lights, close-up camera framing). The team member chose to carry them over; the branch does not touch these two files.
- Local `main` has one unpushed commit `2d40860` (arm_wave verified on the real G2, `robot_play.py`) that is **not** on this branch. Keep it in mind before merging.
- `/workspace/g2sc`: copied from the host branch with `sim/copy_to_container.sh geniesim3`. `/workspace/g2gestures`: rsync of the host `g2-gestures` (incl. the uncommitted viewer fixes).
- `g2dev` (P7.1 line): not run yet.
- Ollama: active, `llama3.3:70b` listed.

## 2. Unit tests (geniesim3, `.venv-sim`)

- First run: **338 passed, 1 failed**. `tests/test_g2_app_dialogue.py` fails because `outputs/samples` does not exist on the lab PC (gitignored, laptop only); `g2_app.py` exits with `cannot open outputs/samples`. The test only skips when the YOLO model is missing, not when the sample folder is missing.
- Workaround: copied 5 sim frames (synthetic people, `full_demo_20261216_131500/raw_frames`) into `/workspace/g2sc/outputs/samples` (not in git).
- Second run: **339 passed**, 0 skipped (sheet expected 334 passed, 1 skipped on the laptop).
- g2-gestures tests: **44 passed**.
- Suggestion: also skip `test_g2_app_dialogue.py` when `outputs/samples` is missing, or ship a small sample set made from sim frames.

## 3. Simulation

### 3.1 `demo_full.sh --check`
Run inside the container (`docker exec … bash -lc 'bash sim/demo_full.sh --check'`; the agent has no TTY for the host wrapper). All OK: container, ROS 2 jazzy, GPU, `.venv-sim`, YOLO weights, Llama warm-up `Ready` (16.3 s, cold load). Output `outputs/check_20261218_143128`.

### 3.2 `demo_full.sh --check --dialogue-check`
**RESULT 40/40 checks passed (model llama3.3:70b)**, no FAIL lines. Output `outputs/check_20261218_143153/dialogue_check.log`.
GPU warning "only 5488 MiB free" is expected (Llama loaded).

Answers read by hand:
- Intent routing correct for all scripted lines and all unseen paraphrases (intro / day / visual / general). Presets 0 ms; Llama routing 250–450 ms; LLM answers 0.45–1.9 s (warm).
- Answers ≤ 2 sentences, neutral, no clothing words in general answers.
- Accuracy: "Donald Trump is the 45th President … serving from 2017 to 2021" — omits his second term (47th President since 2025). Model knowledge cutoff; consider a fixed fact or a prompt note.
- Grammar in one greeting preset: "You have nice blue shirt!" (missing "a").
- "Your suit looks classy!" for person2 comes from the check's scripted perception, not from vision (vision never says "suit": known limit).

### 3.3–3.6
Not run yet.

### 3.7 Robot disappearance (read-only evidence)
- Every earlier full-demo `sim.log` that has the line shows `robot turns with the camera (physics payload unloaded: ['/genie'])` (e.g. `full_demo_20261214_130840/sim.log:470`). **The list contains `/genie`.**
- `/geniesim_assets/robot/G2_omnipicker/robot_fix.usda`: the payloads `robot_physics.usd` (variantSet `Physics`), `robot_sensor.usd` (`Sensor`) and `robot_robot.usd` (`Robot`, the robot geometry) are all variant payloads on the root prim `/genie`. Unloading the payload on `/genie` therefore unloads the robot model too. This supports the leading hypothesis: `spawn_people_publish.py` should deactivate/unload only the physics part (e.g. select the `Physics` variant `None`), not the `/genie` payload.

## 4. Real robot
Not run yet.

## Open issues
- `test_g2_app_dialogue.py` depends on laptop-only `outputs/samples`.
- Suit never detected by vision.
- Router quality on unseen phrasings: good in 3.2 (8/8).
- Llama outdated facts (Trump example).
