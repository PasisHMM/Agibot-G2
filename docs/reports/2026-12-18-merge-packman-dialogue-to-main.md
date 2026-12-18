# Merge of `feature/packman-dialogue` into `main` (2026-12-18)

**Result:** `main` and `origin/main` were moved to `575daa6`, identical to `feature/packman-dialogue`. Only this report was added to `main` afterwards. It was a fast-forward: no conflicts, no merge commit, no file changed by the merge. Previous `main`: `435aff3`. The feature branch was kept.

`main` now has the Packman Llama dialogue, the garment recognition, the greeting wave (still off by default) and the GDK reinstall fix in `g2_demo.sh`.

## Checks before the merge (laptop)

- `main` had no commits missing from the branch. No files are deleted; no pictures or keys are added.
- `g2-shirt-color`: 333 passed, 1 failed, 1 skipped. The failure was `test_g2_app_dialogue.py`, while three test groups ran at the same time. Run alone it passed. The test allows a fixed 8 s for all answers, so a busy computer is the likely cause.
- `g2-gestures`: 36 passed, 2 skipped. All shell scripts pass a syntax check.
- Not run here: real Llama, Isaac Sim, robot.

## Not fully covered by the lab test

- The lab tests did not cover everything: wave on the simulated robot (3.6), the too-close skip on the robot, and the camera calibration guide (written afterwards, not run).
- Known open bugs are listed under "Open issues" in `g2-shirt-color/docs/reports/2026-12-18-lab-packman-dialogue.md`. One of three greetings in the first connected wave test was refused because the robot was busy.

## To do on the lab PC

Its local `main` has its own commit `2d40860` (the wave), which reached this `main` as the copy `8b010af`. So `git pull --ff-only` on `main` will fail there. While still on `feature/packman-dialogue`:

```bash
cd ~/Agibot-G2
git status -sb                      # must show feature/packman-dialogue; uncommitted viewer fixes may be there, keep them
git fetch origin
git log --oneline origin/main..main # expected: only 2d40860
git diff 2d40860 8b010af -- g2-gestures/robot_play.py g2-gestures/gestures/robot/arm_wave.json   # expected: empty
git branch main-backup-20261218 main
git branch -f main origin/main
```

If either output differs from what is expected, stop before the last line. The last line does not touch the working files.

The normal lab command now works without `G2_BRANCH`, because `g2_demo.sh` uses `main` by default.
