# Lab test: `feature/packman-dialogue` (2026-12-18)

Test sheet: `docs/LAB_TEST_2026-12-18_packman-dialogue.md`. Lab PC `Precision-5860-Tower`, run by Claude Code.
Status: steps 1, 2, 3.1–3.5, 3.7 (evidence), 4.1, 4.2 done; 4.3 wave alone OK after GDK update; 4.3 connected: 2 of 3 greetings waved (1 refused, robot busy), repeat within 15 s skipped ("previous wave still running"). 3.6 open.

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

### 3.3 Full demo (`--scene basic --gesture dry-run`)
Run inside the container with `--minutes 15` (no TTY for the host wrapper / Ctrl+C). Output `outputs/full_demo_20261218_143803`.
Startup: all stages OK (Isaac Sim scene, camera topic 70 Hz, YOLO on cuda:0 ~30 fps, Llama bridge ready, dashboard :8080).
Utterances sent with `ros2 topic pub --once /shirt_color/utterance`, 12 s apart. Names are the sheet's scripted test names.

| Said | Answer | Tag |
|---|---|---|
| Hi, my name is Anna. | Hello, Anna, nice to meet you! My name is Packman! You have nice red long-sleeved top! | GREETING 0 ms + wave dry-run START |
| How has your day been? | It was nice, Anna, I just stood here and spoke to other visitors. | PRESET 0 ms |
| Who is Donald Trump? | Donald Trump is the 45th President of the United States, serving from 2017 to 2021. | LLM 2429 ms |
| What color is my shirt? | Your shirt is red, Anna. | LLM 1831 ms |
| Tell me a joke. | Why don't scientists trust atoms? Because they make up everything. | LLM 1758 ms |
| Hey, I'm Max. | Hello, Max, nice to meet you! My name is Packman! I like your light green long-sleeved top! | GREETING 0 ms + wave START |
| How was your day? | Thank you for asking, Max! But nothing special happened today. | PRESET 0 ms (Max, not Anna) |
| Hi, I'm Max. What is the capital of Germany? | Hello, Max, … Your blue long-sleeved top suits you well! The capital of Germany is Berlin. | GREETING 917 ms + wave START |

All 8 as expected. Notes:
- The combined line is logged as one `GREETING` (917 ms, includes the Llama part), not `GREETING` + `LLM` as the sheet says.
- Wave log uses the whole utterance as the name: `[gesture] wave for Hi, my name is Anna.: START (ok)`. `llm_bridge.py:134` passes `a.get("user")`; it should pass the extracted visitor name. Cosmetic.
- No cooldown skip seen (greetings were ≥ 27 s apart; bridge cooldown 10 s).
- Garments: perception over the run: red / blue / light green, all `long-sleeved top` (~1100–1400 frames each, ~200 `unknown` while the camera sweeps). Checked on annotated frames: the red and blue people do wear long sleeves. "light green" for the green person is a shade, OK.
- Robot visibility (3.7): this run (virtual camera) has **no** `physics payload unloaded` line in `sim.log`, and `/genie` is still in the Isaac Sim stage tree. The disappearance trigger did not occur in this mode; the robot was not checked from an outside view.

3.3 evaluation (`evaluation_report.md`): shirt-color accuracy **1.0** on 7211 person observations (red 1.2 m, blue 1.7 m, green 2.2 m), unknown 0.0; YOLO ~14 ms, ~30 fps; Llama 8 questions, 0 failures (median 459 ms incl. presets, p95 2429 ms).
Stopping: the demo was stopped early with SIGINT to `demo_full.sh` (its cleanup trap). Its Isaac Sim process (`spawn_people_publish.py`) and `rqt_image_view` stayed running after the script exited and had to be stopped separately. Same in 3.4. Worth fixing in the cleanup.

### 3.4 Full demo without Llama (`--scene basic --no-llm`)
Output `outputs/full_demo_20261218_144540`. Startup all OK (`LLM=off`, no `llm.log`). The YOLO node answers `/shirt_color/utterance` itself (`respond_to_utterance` true) and only when a name is found.

| Said | `/shirt_color/sentence` |
|---|---|
| Hi, my name is Anna. | Hello Anna, nice to meet you! You have a nice blue long-sleeved top. (votes blue 5/5, 105 ms) |
| How was your day? | (no answer: no name) |
| What color is my shirt? | (no answer: no name) |
| Hey, I'm Max. | Hello Max, nice to meet you! You have a nice blue long-sleeved top. (votes blue 5/5, 102 ms) |
| Who is Donald Trump? | (no answer: no name) |

Camera was on the blue person (2.0 m) at those times. Evaluation: accuracy **1.0** on 2334 observations, unknown 0.0. Template fallback works; without Llama, questions without a name get no answer (by design).

### 3.5 `sim/lab_stop.sh`
Run at 15:18. **It removes the container** (`geniesim docker5.1 down` -> "Removed"), it does not just stop it, although the sheet says "stop" and section 0 says not to delete or recreate `geniesim3`. Nothing important lost: image, volumes `geniesim3-isaacsim-kit-cache` / `geniesim3-ovrtx-cache` and the workspace (`/workspace` = host dir, incl. `.venv-sim`, `outputs/`) are outside the container; only things installed inside it (e.g. `/opt/pyspy`) are gone. `lab_start.sh` recreates it. Fix the sheet or `lab_stop.sh` (use `docker stop`).

### 3.6
Not run.

### 3.7 Robot disappearance (read-only evidence)
- Every earlier full-demo `sim.log` that has the line shows `robot turns with the camera (physics payload unloaded: ['/genie'])` (e.g. `full_demo_20261214_130840/sim.log:470`). **The list contains `/genie`.**
- `/geniesim_assets/robot/G2_omnipicker/robot_fix.usda`: the payloads `robot_physics.usd` (variantSet `Physics`), `robot_sensor.usd` (`Sensor`) and `robot_robot.usd` (`Robot`, the robot geometry) are all variant payloads on the root prim `/genie`. Unloading the payload on `/genie` therefore unloads the robot model too. This supports the leading hypothesis: `spawn_people_publish.py` should deactivate/unload only the physics part (e.g. select the `Physics` variant `None`), not the `/genie` payload.

## 4. Real robot

### 4.1 Lab script (`G2_BRANCH=feature/packman-dialogue`, default config, Llama dialogue)
Run `20261218_155101`, started from a Terminal tab; the team member typed the sudo password and answered all prompts.
- First attempt (run `20261218_154913`) stopped at P0 because the safety question got the default "N"; nothing ran. Second attempt went through.
- P2–P6 OK (card `enp0s31f6`, robot ping 0.2–0.4 ms, GDK OK, camera 640×400 JPEG).
- **P7.1** `code: branch feature/packman-dialogue at b94cd10` (branch tip, includes `f32b623`).
- **P8.0** `Llama llama3.3:70b ready`.
- P8.3 live picture confirmed on `http://localhost:5001`.

P8.5 greetings (names replaced):

| Person | ROBOT | Real color | Correct |
|---|---|---|---|
| person1 | … You have nice brown top! | light brown | yes |
| person2 | … I like your gray sleeveless top! | red | **no** |
| person3 (person2 again, typed "&lt;name&gt;2") | Hello, &lt;name&gt;, … Your dark red sleeveless top suits you well! I didn't quite understand that, could you please say something I can respond to? | dark red | yes |
| person4 | … You have nice dark red sleeveless top! | dark red | yes |
| person5 | … I like your gray long-sleeved top! | gray | yes |

**4/5 colors correct.** Greetings are presets via rules (0.1–0.5 ms), except "my name is &lt;name&gt;2" (1106 ms).
Findings:
- "my name is &lt;name&gt;2": the name is cut before the digit and the leftover "2" is treated as a second request, so a Llama clarification ("I didn't quite understand that …") is appended to the greeting. Names with digits / trailing junk should not produce a second part.
- person2 got "gray sleeveless" while wearing red: wrong color and probably wrong garment. The same person was correct a moment later (dark red).
- Greeting preset grammar again: "You have nice brown top!" (missing "a").
- No web-page questions (day / visual / general / joke) were asked on the robot in this run, so Llama answer quality and latency on the robot are **not tested** yet.
- `gesture` is `null` in `results.jsonl` (the lab script never passes `--gesture`, as intended).
- Results: `~/g2_lab_results/G2_results_20261218_155101.tar.gz` (pictures and names stay on the lab PC). The script stopped the program and the `g2dev` container (P9.1, P9.2).

### 4.2 Wave dry run on the robot (no motion)
`g2dev` on `feature/packman-dialogue` at `b94cd10`; `g2_app.py --source g2 --tts print --asr none --dialogue llama --save-raw --gesture dry-run` (no `LD_PRELOAD` needed). Startup: `backend=dry-run min_distance=1.5 m cooldown=15.0 s`, Llama loaded. Typed in the terminal; names replaced.

| Said | ROBOT | intent (source, ms) | gesture |
|---|---|---|---|
| hi, my name is person6 | … Please step a little closer so I can see you. | intro (rules, 0.6) | skip (no target person) |
| hi my nyme is person1 (typo) | … You have nice gray long-sleeved top! | intro (**llm**, 525) | START (ok), 1.85 m |
| hi, my name is person1 (+76 s) | … I like your gray long-sleeved top! | intro (rules, 0.1) | START (ok), 1.90 m |
| How was your day? | It was nice, person1, I just stood here and spoke to other visitors. | day (rules, 0.1) | – |
| What color is my shirt? | Your shirt is gray, person1. | visual (rules, 1675) | – |
| Who is Donald Trump? | Donald Trump is the 45th President …, serving from 2017 to 2021. | general (llm, 1639) | – |
| Tell me a joke. | Why don't scientists trust atoms? Because they make up everything, person1! | general (llm, 992) | – |

- The gate works for "no person" and "≥ 1.5 m → START". The dry run printed "the robot would wave now"; **the robot did not move (as designed)**. The team noticed that and asked why: a real wave is 4.3.
- Not tested: cooldown (second greeting came 76 s later, > 15 s) and "person too close" (< 1.5 m).
- Router: the typo "nyme" was missed by the rules but caught by Llama routing (525 ms). Llama answers on the robot: 1.0–1.7 s.
- Same Trump answer as in the sim (outdated).
- A Backspace typed in the terminal reached the app as `\x7f` ("\x7fHow was your day?"); still routed correctly.

### 4.3 Real wave
- Wave code: `g2-gestures/robot_play.py` + `gestures/robot/arm_wave.json` (run safely on the real G2 on 2026-12-16, right arm), cherry-picked onto this branch from local `main` (`2d40860` -> `8b010af`). Joint values unchanged.
- `g2-shirt-color/robot/lab_wave.sh` (`6aab8e2`): plays `arm_wave` once via `robot_play.py` (contact collision detection on, planned `move_arm_joint` per keyframe, back to the start pose), with the libexpat `LD_PRELOAD`. Exit 0 = done.
- Backend: **command** (separate process), not python: `robot_play.py` does its own `gdk_init()`/`gdk_release()`, which plan E2 forbids inside `g2_app.py`.
- Tested without the robot: `bash -n`; run with a fake `python3` (paths, args, `LD_PRELOAD` right, exit 0); through `CommandBackend("bash robot/lab_wave.sh").wave()`; `poses()` gives the 8 verified keyframes; g2-gestures tests 44 passed.
- `g2dev` clone (`/root/g2_code/Agibot-G2`) fast-forwarded to `6aab8e2` from a local git bundle (nothing pushed).
- **Run attempt (E3 step 2, wave alone; team member's go, E-stop manned): the arm did not move.** `robot_play.py` read the start pose (`[-1.569, -1.575, 1.571, -1.571, 0.001, -0.001, -0.004]`), then `move_arm_joint` failed before any motion: `Failed to get configmc_impl_config.json: response timeout` / `MoveArmJoint request config failed` → keyframe 1 REJECTED, exit 1.
- Read-only status: `control_mode = 255`, `mode = 0`, `error_code = 0`, no collision pairs. On 2026-12-16 (wave OK) it was `control_mode = 1` (joint position control).
- With the team's OK, `set_control_mode(1)` was tried once: `ControlModeRequest failed` (empty reason); still 255. No motion.
- Conclusion: the robot's motion-control service was not ready / not answering.
- After a robot restart by the team: link OK, `control_mode` still 255, arm at the same start pose. Retry of E3 step 2 (team's go, E-stop manned): **same failure** (`mc_impl_config.json: response timeout`, keyframe 1 rejected, no motion).
- `mc_impl_config.json` is not stored in `g2dev`; the GDK fetches it from the robot on each move. Joint-state reads work, so the link is fine; only this robot-side config/motion service does not answer. This timeout never appeared on 2026-12-16 (the only rejection then was "Initial state validation failed", fixed by the tablet's pose reset).
- Third try (15:16, after the team reported the robot can move again): **same failure**, no motion; `control_mode` still 255 before the try.
- Fourth try (15:17, team asked to try again): **same failure**, no motion.
- PC side compared with 2026-12-16: same link (`enp0s31f6`, MTU 1500), same command. Only difference found: `geniesim3` was running (host network). Stopped it (sheet 3.5) to rule it out; wave not yet retried after that.
- After that the team moved the arms with the tablet; the tablet's own plan stopped at path_index 12 (planner: left thumb `hand_l_thumb_dip_link_0` vs `body_link2_0`, dist 0). Current pose then collision-free (no pairs), `control_mode` = 3 (motion service answering), right arm start `[-1.466, -1.184, -0.481, -0.163, 0.791, -0.1, -0.034]`.
- Fifth try from that pose (15:23, team's go): **same `mc_impl_config.json` timeout**, no motion. So the robot can move (tablet), but config requests from the PC get no reply.
- Checked, same as 2026-12-16: second NIC `enp3s0` (192.168.50.10) up then too; GDK DDS config `conf/dds/gdk_ros_domain.xml` (domain 4, peer 10.42.1.101, whitelist `${DEV_IP}`, unset then and now).
- Wednesday's session log: the wave ran while `g2_app.py` was connected (robot `mode=1`, `control_mode=1`). Tried the same today (g2_app dry-run running, robot `mode` 1): **same timeout**, no motion. Not the cause.
- **Root cause found (read-only):** `move_arm_joint` first asks the robot service `/gdk/config_service` (looked up in the robot's etcd registry, port 2379). The registry shows our client (`10.42.1.50`) but **no robot process serving any `/gdk/*` service**. `~/.cache/agibot/app/bin/mode_switch` reports `current mode: idle`. GDK docs: `Config request timeout` = robot-side GDK service not ready; modes `base` (motion control), `develop`, `base-fastdds`, switched with `mode_switch --mode <m>`. The robot restarts today likely left it in `idle`.
- Note: `mode_switch` without `--mode` only prints the current mode and exits (checked: robot services unchanged).
- With the team's OK: `mode_switch --mode base` -> `switch to base mode success` (mode `base-gsa`). Still the same timeout.
- **Real cause: robot software update.** Robot logs (served on `http://10.42.1.101:8849/`: `ota.INFO`, `robot_version.INFO`) show an OTA upgrade finished 2026-12-17 21:49 robot time (= 14:49 CET), after Wednesday's working wave. The robot now ships `agibot_gdk 4.2.5`; `g2dev` had `4.1.5` (installed 2026-12-07). The old client's config request is no longer answered.
- **Fix:** in `g2dev`, backed up `~/.cache/agibot/app` to `app.bak_gdk415_20261218`, ran the robot's `install.sh` (port 8849) -> `agibot_gdk 4.2.5`; re-added the local `LD_PRELOAD` libexpat line that the old `env.sh` had. Zero-motion move (target = current pose) -> `0` (success).
- **E3 step 2, wave alone (team's go, E-stop manned): OK.** From start `[-1.463, -1.184, -0.481, -0.163, 0.791, -0.1, -0.034]`: keyframes 1-8 ok, returned to start, collision pairs none, error 0, exit 0.
- Code changes: `lab_g2/g2_demo.sh` P5.2 now reinstalls the GDK when the robot's `server_installer.tar.gz` size differs from the last install (marker `~/.cache/agibot/.installer_size`, old copy in `app.prev`); `robot/lab_wave.sh` prints the cause and fix when it sees this timeout. Tested without the robot (syntax, fake python3 ok/fail cases).
- Earlier side-finding: the tablet's own motion plan failed (left thumb vs body) independent of this.

**E3 step 3, connected test (team's go, E-stop manned).** `g2dev` at `5e925bb`:
`python3 g2_app.py --source g2 --tts print --asr none --dialogue llama --gesture command --gesture-cmd "bash robot/lab_wave.sh" --gesture-confirm-estop`
-> `backend=command min_distance=1.5 m cooldown=15.0 s ** MOVES THE ROBOT **`. Greetings typed in the terminal:

| Time | Said | ROBOT | gesture | Result |
|---|---|---|---|---|
| 15:43:22 | hi, i am person1 | … You have nice gray long-sleeved top! | START (ok), 1.56 m | **wave failed, no motion**: both arm requests (keyframe 1, return) refused by the robot: `JointControlRequest failed, reason: Motion plan request service is already processing, skipping` |
| 15:44:15 | hi, my name is person1 | … I like your gray long-sleeved top! | START (ok), 1.61 m | **waved**: keyframe 8 ok, returned to start, collision pairs none, error 0 |
| 15:44:20 | ok | What brings you to the lab today, person1? | – | the app kept answering while the wave ran |
| 15:44:53 | hi, my name person7 (no "is") | Hello, person7, … Your black top suits you well! | START (ok), 2.12 m | **waved**: same, error 0 |

- **The greeting -> wave hook works on the real G2**: 2 of 3 greetings waved, the app stayed responsive, and a second GDK process (`robot_play.py`) next to `g2_app.py`'s GDK session works.
- First failure: the robot's motion planner was still busy with another plan (cause unknown; the earlier waves had finished at ~15:35). `lab_wave.sh` reported exit 1 and `g2_app` logged `wave failed`, nothing moved. Possible fix: retry a refused keyframe once after ~1 s in `robot_play.py` (not done).
- **Repeat greeting within 15 s (g2_app restarted, new tab):** 15:47:50 `hi, my name is person1` -> START (ok), 2.27 m, waved (keyframe 8 ok, error 0). 15:47:58 (+8 s) same greeting -> `skip (previous wave still running)`, no second wave. The repeat is blocked as required.
- `skip (cooldown …)` itself cannot appear with this wave: the cooldown counts 15 s from START (`gesture.py:54`), but one wave takes ~25–30 s, and the "still running" check (`gesture.py:51`) comes first. So on the robot the busy check is the guard; the cooldown only matters for waves shorter than 15 s. Option: count the cooldown from the END of the wave (not changed).
- The GDK writes `python3.10.log.INFO.*` into the working folder (`g2-gestures/` for the wave); that is where the refusal reason was found. g2_app only shows the last 3 output lines.
- Too-close skip (< 1.5 m) not tested on the robot.

## Open issues
- `test_g2_app_dialogue.py` depends on laptop-only `outputs/samples`.
- Suit never detected by vision.
- Router quality on unseen phrasings: good in 3.2 (8/8).
- Llama outdated facts (Trump example).
- Wave log line shows the utterance instead of the visitor name (`llm_bridge.py:134`).
- `demo_full.sh` cleanup leaves Isaac Sim and `rqt_image_view` running after SIGINT (seen in 3.3 and 3.4).
