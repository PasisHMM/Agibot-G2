# Lab PC script: G2 robot + YOLO shirt-color demo

One script, `g2_demo.sh`, runs every step of the lab guide
("G2 robot: connect to the lab PC and run the YOLO shirt-color demo", steps P0.1–P10.2).
It runs the automatic steps by itself and stops only when a person has to do something
(safety check, cable, standing in front of the robot, checking the color).
**Without `--wave` it never moves the robot**; it only reads the head camera. With `--wave` the right arm waves once after a greeting (see Options).

Step-by-step guide for the lab (version 2, Dec 16, 2026, with the P6.1 camera-test fix):
[G2 Robot Connect to the PC and run the YOLO Shirt Color Demo.md](G2%20Robot%20Connect%20to%20the%20PC%20and%20run%20the%20YOLO%20Shirt%20Color%20Demo.md)

## Run it

On the lab PC, open a normal terminal (Ctrl+Alt+T). The prompt is `sf@...`, not `root@...` or `isaac-sim@...`.
Paste this line (Ctrl+Shift+V) and press Enter:

```bash
bash <(curl -fsSL https://raw.githubusercontent.com/PasisHMM/Agibot-G2/main/g2-shirt-color/lab_g2/g2_demo.sh || wget -qO- https://raw.githubusercontent.com/PasisHMM/Agibot-G2/main/g2-shirt-color/lab_g2/g2_demo.sh)
```

The same line works the first time (about 45 min of installs) and every later time (about 2 min).
"Once" steps check first and skip what is already done.

Options go after the closing bracket, for example `bash <(curl ... ) --stop`:

| Option | Does |
| --- | --- |
| `--stop` | stop the program, save the results, stop the container (P9.1, P10.1, P9.2) |
| `--collect` | only save the results (P10.1) |
| `--no-pull` | do not update our code from GitHub |
| `--keep` | leave the program and container running at the end |
| `--wave` | **moves the robot**: the right arm waves once after a greeting (person ≥ 1.5 m, 15 s apart, max 20); asks for the emergency-stop person first |

Environment overrides: `G2_IF=enp5s0` (network card), `G2_REPO_URL=...`, `G2_TEXT_PREFIX="my name is"`, `G2_APP_CONFIG=configs/robot_face_exposure.yaml` (extra config for the program, e.g. the face-based exposure backup).

## What the person does

| Step | The script asks |
| --- | --- |
| P0.1–P0.4 | confirm the safety points (`y`) |
| — | type the PC password once (for `sudo nmcli`) |
| P1.1 | plug the cable into the robot's **Debug** port and the PC, press Enter |
| P2.1 | only if several network cards have a cable: type the number of the right one |
| P8.3 | confirm the live picture in the browser (opens automatically) |
| P8.4 | type the person's name (Enter = Anna), stand 1–3 m in front of the robot, press Enter |
| P8.6 / P10.2 | is the color correct (`y`/`n`), type the real shirt color |
| end | `q` = no more people, Enter = stop and save. Then unplug the cable (P9.3) |

## Output

Everything goes to `~/g2_lab_results/`:

- `G2_results_<time>.tar.gz`: send this to the project team. It holds `outputs/app/` (`results.jsonl`,
  `*_trigger.jpg`, the program log), the run log, `colors_<time>.csv` (real vs. named color) and `summary_<time>.txt`
  (which parts reached ✅, the camera-test line).
- If the script stops with an error, it prints the step ID, the error and what to do, and still saves the results tarball.

## How it works (for the team)

- Host part: NetworkManager connection `g2-debug` (10.42.1.50/24, `ipv4.never-default`), ping, Docker container `g2dev`
  (`ubuntu:22.04`, `--network host`, `~/g2_code` mounted at `/root/g2_code`, kept alive with `sleep infinity`).
  If the user is not in the `docker` group it falls back to `sudo docker` for the run.
- Container part: the script writes `/tmp/g2lab.sh` into the container and runs one step per `docker exec`
  (`p51` … `p73`, `run_app`, `stop`, `trigger`, …). Each GDK/app step sources `~/.cache/agibot/app/env.sh` itself.
- `g2_app.py` is started with `docker exec -d`, stdin closed, output in `outputs/app/app_<time>.log`;
  the script waits for `ready.`. Triggers use `POST /trigger`; the answer is the next `ROBOT:` line in the log.
- Stop: `pkill -INT -f g2_app.py` (the app releases the GDK on Ctrl+C), then a check that port 5001 is closed.
- Ctrl+C in the script also stops the program and saves the results.
- Never calls `mc_example.py`, `MotionControl`, `direct_move`, `normal_navi` or anything else that moves the robot.
