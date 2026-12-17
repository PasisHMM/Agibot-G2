# Review: what the lab PC pushed to GitHub (2026-12-16)

## What arrived on `origin/main`

`git fetch`: `origin/main` went `f10c6e8 → 386f7a1`. That is a merge commit, `Merge remote-tracking branch 'origin/main'`, made on the lab PC after my P6.1 fix was pushed.

The lab's own history is now on GitHub: 15 commits on top of `6833ba7` (`feature/isaac-sim-llama-integration`).

- The 11 known lab commits from 2026-12-14: `ce5228d fcd4f4a 7d1df5e aaeaf0f 85ad187 2d06777 6bcb5e1 07449e3 8d99b90 d4527d9 12c59b5`.
- 4 docs commits:
  - `e1a0687` `docs/reports/2026-12-14-lab-pc-full-session.md`
  - `61c96bf` `docs/LAB_PC_SYSTEM_MAP.md`
  - `5e51986` `docs/OLLAMA_LLAMA.md`
  - `bb49e4e` `docs/USABILITY_TEST_FULL_DEMO.md`, new, dated 2026-12-16. It is a 10-minute test plan: `demo_full.sh --scene extended`, 6 people, dashboard `:8080`, Llama questions 1–5, plus an empty test record. It contains **no results yet**.

`origin/feature/isaac-sim-llama-integration` is unchanged (`6833ba7`). All lab work is now on `main` only.

## Checks

| Check | Result |
|---|---|
| Merge with my P6.1 fix | Clean. `g2-shirt-color/lab_g2/` on `386f7a1` is identical to `f10c6e8` (`git diff f10c6e8 386f7a1 -- g2-shirt-color/lab_g2` is empty). The fixed `g2_demo.sh` and guide v2 survived. |
| Tests on `386f7a1` (fresh worktree, laptop `.venv`) | `g2-shirt-color`: **131 passed, 2 skipped**. `g2-gestures`: **36 passed, 2 skipped**. |
| `bash -n` on all `sim/*.sh`, `lab_g2/*.sh`, `g2-gestures/*.sh` | OK |
| Token scan (`ghp_…`, `github_pat_…`, `gho_…`) on the tree and on the history since 2026-12-13 | No token found. The full-session report only *mentions* that a token was pasted into chat and must be revoked. |
| Not run | Isaac Sim, ROS 2, Docker, Ollama and the robot (lab PC only) |

## Findings

1. **The lab's uncommitted gestures fix is NOT on GitHub.**
   - The 2026-12-14 lab reports describe a fix that was never committed in `g2-gestures/gesture_app.py` and `gestures_core/isaac_rig.py`:
     - default lights;
     - the close-up camera `clippingRange`;
     - `ClearXformOpOrder`;
     - the bbox walk-up;
     - `camera:` diagnostics.
   - `git grep LAST_CAMERA|clippingRange|add_default_lights` on `origin/main` finds nothing.
   - It exists only as uncommitted files on the lab PC, and as my reconstruction `c9856c4` on local branch `lab-fixes-reconstructed`.
   - Options:
     - **A (preferred):** commit and push the real files from the lab PC.
     - **B:** cherry-pick `c9856c4` from here.
2. **My reconstruction is now obsolete** for everything else. On the 14 code files, `lab-fixes-reconstructed` and `origin/main` differ in detail only (255+/284−), because the real lab commits are now on GitHub. Keep the real ones.
   - From `lab-fixes-reconstructed`, only these are still worth bringing over:
     - the gestures fix above (if the lab does not push its own);
     - my reports `2026-12-15-lab-pc-unpushed-work-analysis.md` and `2026-12-15-g2-robot-lab-run-assessment.md` (specialist e-mail and answers).
   - None of this is pushed.
3. **Security: how did the lab PC push?**
   - On 2026-12-14 it had no credentials, and a token had been pasted into chat. That token must be revoked in any case.
   - If a token or password is now stored on the shared lab PC (`git config --global credential.helper`, `~/.git-credentials`), anyone using that PC can push to the repository.
   - After the session, check and remove it:
     ```bash
     git config --show-origin --get-all credential.helper
     ls -l ~/.git-credentials
     ```
     Or prefer a short-lived fine-grained token limited to this repository.
4. **The old-script warning still applies.** Today's merge was made in the lab checkout `~/Agibot-G2`. The camera script runs from `bash <(curl …/main/…/g2_demo.sh)`, which now serves the fixed version. A local `~/g2_demo.sh` copy is still the broken one.
5. **Usability test is ready but empty.** Fill in `docs/USABILITY_TEST_FULL_DEMO.md` → "Test record" and commit it with the run folder `full_demo_<date>_<time>/` (llm.log, conversations.jsonl).

## Local state (this laptop)
- New local branch `main`, tracking `origin/main` at `386f7a1`. This report is committed there and **not pushed**.
- `lab-g2-p61-fix` (`f10c6e8`) is fully contained in `main`.
- `lab-fixes-reconstructed` (local only): see finding 2.

---

## Update 2026-12-17: the second lab push (`386f7a1..eeac685`, 4 commits from 2026-12-16)

| Commit | What |
|---|---|
| `a4579a8` | `requirements.txt`: `numpy==2.2.6` for Python < 3.11 (2.5.3 needs 3.11+; it broke P7.2 in the container). `g2_demo.sh`: also asks for the real color of answers typed on the web page (`colors_*.csv` gets an `asked_from` column). |
| `eaf78d1` | `ros2_node.py` (sim YOLO node): the watchdog also acts when the **first** frame never arrives although the topic has a publisher. New parameter `first_frame_timeout_s` (20 s). |
| `9eeb63e` | `g2_demo.sh`: web answers given while P8.3 waits are counted from before the app starts, so they are asked about as well. |
| `eeac685` | `g2-shirt-color/lab_g2/results/2026-12-16/`: text logs of the 9 real-robot runs. The pictures are deliberately left out (faces, public repo). |

### Real robot result (2026-12-16): **the demo works end to end**

- **P6.1 fix confirmed on the real GDK.**
  - The run at 12:58 still used the old script and stopped with the known source-line symptom.
  - All 6 runs with the new script passed P6.1: `CAMERA OK: 640 x 400 … Encoding.JPEG`.
  - No `terminate called` / `gdk_release failed` in any `camera_test_*.txt`. So `close_camera()` → `gdk_release()` closes the GDK **cleanly**, and the C++ crash really came from the wrong order.
- **T03–T05 passed** (run 13:17, P7.2): all four imports OK, `agibot_gdk` + `cv2` + `torch` + `ultralytics` in both orders. So GDK, OpenCV, PyTorch and YOLO run together in one process in the container. That is question 2 to AgiBot, now answered by test for our setup.
- **`LD_PRELOAD` was not needed.** No `NOTE: GDK libexpat …` line appears in the logs. The container `g2dev` was already fixed on 2026-12-07; whether by the ChatGPT `env.sh` line or by the `libexpat1` upgrade is not visible. The automatic fallback stays in the script for a new container.
- **P8 demo:** 21 answers in total, each in about 0.1 s.
  - Robot detections: `conf` 0.84–0.95, distances 0.67–1.84 m.
  - Two answers were `skipped` with a correct reason: "no torso visible", "too small or turned sideways".
- **Run problems were not caused by the code:**
  - 13:48: stopped at P1.2 (cable link).
  - 14:13: the robot was not connected.
  - 13:55, 14:03, 14:05: web answers had no real colors recorded. Fixed in `9eeb63e`.
- **Shirt-color accuracy** (only answers with a real color recorded): **2 of 5 correct**.
  - Correct: gray → gray, twice.
  - Wrong: beige → "dark brown"; gray → "black"; dark green → "black".
  - The errors all come from dark or neutral clothes under lab light. The README notes the same: a beige jacket becomes brown/black/gray depending on pose.
  - Too few samples for a number; this is the next quality topic. Candidates: white balance from the robot's JPEG, the lightness thresholds between black/gray/brown in `color.py`, and the `second_color` share.

### Review of the code changes

- `pytest` on `eeac685` (`g2-shirt-color`, laptop venv): **131 passed, 2 skipped**. `bash -n g2_demo.sh`: OK. `py_compile ros2_node.py`: OK.
- `g2_demo.sh` web-answer recording:
  - `ask_color` reads from `/dev/tty` inside a loop fed by process substitution, which is correct: it does not eat the loop input.
  - `SEEN` is set before the app starts and after each script answer, so nothing is asked twice.
  - Edge case: if the user types `q` while web answers are still pending, the final `record_web` after the loop catches them. OK.
- `ros2_node.py` first-frame watchdog:
  - The logic looks right. While Isaac Sim is not publishing yet (`count_publishers == 0`), the timer is reset, so there are no false restarts during the 1–3 min sim start.
  - **No unit test** was added for `camera_stalled()`. It is easy to test with a fake node: `seq=0`, publishers 0/1, time passed. Suggested follow-up.
- `requirements.txt` environment markers are fine. The laptop (Python ≥ 3.11) keeps numpy 2.5.3.

### Still open

1. **The gestures fix is still not on GitHub.** There is no `LAST_CAMERA` / `clippingRange` / `add_default_lights` in `origin/main:g2-gestures`. It lives only on the lab PC (uncommitted) and in my reconstruction `c9856c4`.
2. **Privacy:** the public repo now contains people's first names linked to their clothing colors, positions and times. The pictures were correctly left out. If anyone is not a team member, or did not agree, replace the names with `person1…` in `colors_*.csv`, `app/*.log` and `results.jsonl` (`name`, `sentence`). Deleting files later does not remove them from git history.
3. The answer from AgiBot to the specialist questions is still pending. Questions 1 and 2 are now answered in practice for our setup (see above). Question 3 (concurrent camera use) is untested.
4. The token from 2026-12-14 still needs to be revoked. Check the credentials on the lab PC (finding 3 above).

### Local state
- Local `main` was rebased onto `origin/main` (`eeac685`). This report is updated and committed there, **not pushed**.
