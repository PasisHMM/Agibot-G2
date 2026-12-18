# Real G2 robot runs, 2026-12-18 (lab PC, branch `feature/packman-dialogue`)

Text logs of the lab test `docs/LAB_TEST_2026-12-18_packman-dialogue.md`, steps 4.1–4.3. Full write-up:
`g2-shirt-color/docs/reports/2026-12-18-lab-packman-dialogue.md`.

No pictures (faces; public repository) and no names: the people are `person1` … `person5` in every file here.
The originals stay on the lab PC in `~/g2_lab_results/G2_results_<time>.tar.gz`. Times are CET unless noted;
the robot's own logs use its clock (CET + 7 h).

| File | What's in it |
|---|---|
| `run_<run>.log`, `summary_<run>.txt` | `g2_demo.sh` output (4.1). 15:49 stopped at P0 (safety question answered "N"), 15:51 full run |
| `camera_test_155101.txt`, `colors_155101.csv` | P6.1 camera test; robot's sentence, correct?, real color per greeting (4/5 correct) |
| `app/app_20261218_155101.log` | shirt-color program log of the 4.1 run |
| `app/results.jsonl` | the 12 answers of the day (4.1: 5 greetings; 4.2: 3 greetings + 4 questions), with `gesture` decisions |
| `terminal_4.2_wave_dry_run.log` | 4.2: `g2_app.py --gesture dry-run`: START at 1.85 m / 1.90 m, skip with nobody in view |
| `terminal_4.3_wave_tries.log` | 4.3: seven tries of `robot/lab_wave.sh`; 1–6 timed out (no motion), 7 waved after the GDK update |
| `robot_logs/ota_upgrade_2026-12-17.txt` | robot update log excerpt: upgrade finished 2026-12-17 21:49 robot time (14:49 CET) |
| `robot_logs/robot_gdk_version_2026-12-18.txt`, `pc_gdk_version_before.txt` | robot ships `agibot_gdk 4.2.5`; `g2dev` had `4.1.5` |

## Why the wave did not move first, and the fix

After the robot's update on 2026-12-17 the robot runs GDK 4.2.5, `g2dev` still had 4.1.5 (installed 2026-12-07; the
lab script skipped the install whenever any GDK existed). Every arm move from the PC first asks the robot for
`mc_impl_config.json`; with the old GDK no robot service answered: `response timeout`, keyframe 1 rejected, no motion.
Reinstalling the GDK from the robot fixed it. `lab_g2/g2_demo.sh` (P5.2) now reinstalls when the robot's installer
changed, and `robot/lab_wave.sh` prints this explanation when it sees the timeout.

## Commands used (in order)

All robot commands run inside the `g2dev` container (`docker exec -it g2dev bash -lc '…'`) after
`source ~/.cache/agibot/app/env.sh`, in `/root/g2_code/Agibot-G2/g2-shirt-color`, unless noted.
Every command that can move the arm ran only after the team member's go, with a person at the E-stop.

```bash
# 4.1 lab script (host; never moves the robot)
G2_BRANCH=feature/packman-dialogue bash <(curl -fsSL https://raw.githubusercontent.com/PasisHMM/Agibot-G2/feature/packman-dialogue/g2-shirt-color/lab_g2/g2_demo.sh)

# 4.2 wave dry run (no motion)
python3 g2_app.py --source g2 --tts print --asr none --dialogue llama --save-raw --gesture dry-run

# 4.3 one wave alone (MOVES THE RIGHT ARM)
bash robot/lab_wave.sh

# robot status, read-only
python3 -u -c "import time, agibot_gdk as g; g.gdk_init(); r=g.Robot(); time.sleep(2); s=r.get_motion_control_status(); print(s.control_mode, s.mode, s.error_code); g.gdk_release()"

# tried once (team's OK), refused while the GDK was too old
python3 -u -c "import time, agibot_gdk as g; g.gdk_init(); r=g.Robot(); time.sleep(2); print(r.set_control_mode(1)); g.gdk_release()"

# accepts motion commands? (zero motion: target = current pose)
python3 -u robot/gdk_zero_move_check.py

# robot side, read-only, from the host: registry (etcd :2379) and robot GDK version (:8849)
python3 robot/gdk_robot_check.py
curl -s http://10.42.1.101:8849/              # robot log index: ota.INFO, robot_version.INFO, state_changes.log, ...

# robot GDK mode: without --mode it only prints "current mode" (was: idle)
~/.cache/agibot/app/bin/mode_switch
~/.cache/agibot/app/bin/mode_switch --mode base      # team's OK -> "switch to base mode success" (base-gsa)

# THE FIX: GDK from the robot (backup first; re-add the libexpat line the old env.sh had)
cd ~/.cache/agibot && cp -a app app.bak_gdk415_20261218
curl -fsSL http://10.42.1.101:8849/install.sh -o /tmp/gdk_install.sh && bash /tmp/gdk_install.sh
echo "export LD_PRELOAD=/usr/lib/x86_64-linux-gnu/libexpat.so.1" >> ~/.cache/agibot/app/env.sh
echo 229013988 > /root/.cache/agibot/.installer_size     # marker for the new P5.2 check (installer size)
```

The `g2dev` code clone was updated from the lab PC repo with a local git bundle (no push needed):
`git bundle create ~/g2_code/packman.bundle feature/packman-dialogue`, then in `g2dev`
`git fetch /root/g2_code/packman.bundle feature/packman-dialogue && git merge --ff-only FETCH_HEAD`.
