# 2026-12-06 – Lab PC script for the G2 shirt-color guide

## Task

Turn the lab-worker guide "G2 robot: connect to the lab PC and run the YOLO shirt-color demo" (steps P0.1–P10.2)
into Linux bash scripts. The lab worker should only do the manual parts and start everything with one copy-paste line
from GitHub. Edit the guide to match.

## Result

- `g2-shirt-color/lab_g2/g2_demo.sh`: one host script for the whole guide. Start it with one line:
  `bash <(curl -fsSL https://raw.githubusercontent.com/PasisHMM/Agibot-G2/main/g2-shirt-color/lab_g2/g2_demo.sh || wget -qO- …same URL…)`
  - Runs every ⚙️ step by itself. Stops for 👤 steps: safety confirmation (default *no*), cable, card choice only when it
    is ambiguous, live picture, name and standing, correct color and real color. The color answers go to `colors_<time>.csv`,
    so P10.2 is collected by the script.
  - "Once" steps check first and skip if already done (connection `g2-debug`, container `g2dev`, apt tools and protobuf,
    GDK `env.sh`, repo clone, Python imports, model file). The same line works the first time and every later time.
  - Stops at the first failed check. It prints the step ID, the error and a fix taken from the guide's troubleshooting
    table. It still writes `~/g2_lab_results/G2_results_<time>.tar.gz` (outputs/app, run log, colors CSV, summary).
  - Options: `--stop`, `--collect`, `--no-pull`, `--keep`. Env: `G2_IF`, `G2_REPO_URL`, `G2_TEXT_PREFIX`.
- `g2-shirt-color/lab_g2/README.md`: usage, the person's part, the output, how it works.
- The guide (outside the repo, `Smart Factory/G2 robot connect to the lab PC and run the YOLO shirt-color demo.md`):
  - New "⭐ Fast way: one command" section at the top, with a table of what the script asks and what the person does.
  - The step overview's last column now describes what the script does (P3.2, P8.6, P10.2 updated).
  - "Notes for automation" replaced by "How the script works".
  - Parts 0–9 kept as "Manual way (only if the script cannot be used)".
  - New troubleshooting rows for script messages; "What to send back" points to the tarball.

## Design decisions

- **One file instead of several scripts.** The lab worker needs only one URL. The container part is embedded as a heredoc
  and written to `/tmp/g2lab.sh` inside `g2dev` on every run. It is run step by step with `docker exec` and `</dev/null`,
  so nothing can read the script's stdin. `curl | bash` is not used because prompts would read the script itself.
  `bash <(…)` keeps the keyboard. All prompts also read `/dev/tty`.
- **Container** is created detached (`sleep infinity`, `--network host`, `~/g2_code:/root/g2_code`). If an old
  container has no host network or does not stay running, the script asks before deleting and recreating it.
- **Network card selection:** ethernet devices with a cable (carrier=1 or NM state `connected`). Devices that carry the
  default route (the PC's normal internet) are excluded unless they are already bound to `g2-debug`. If `g2-debug`
  exists for another card, its `interface-name` is changed. Added `ipv4.never-default yes`, which goes with the guide's
  "do not add a gateway".
- **sudo:** asked once at the start, kept alive in the background during the run. If the user cannot use docker, the
  script falls back to `sudo docker` and prints the permanent `usermod` fix.
- **App start:** `docker exec -d … exec python3 -u g2_app.py --source g2 --tts print --asr none`, stdin `/dev/null`.
  `stdin_loop` just ends on EOF, and the main loop is not affected (checked in `g2_app.py`). The script waits up to
  90 s for `ready.`, then checks `GET /result`.
- **Trigger/answer:** `POST /trigger`, then the first `ROBOT:` line after the log position taken before the trigger.
  P8.7 compares the `results.jsonl` line count and the `*_trigger.jpg` count before and after.
- **Camera test** calls `gdk_init`/`gdk_release` if the module has them (as `g2_adapter.G2Session` does). The guide's
  snippet did not call them.
- **Results** are pulled out of the container with `docker exec tar`. This does not depend on the mount path or file
  owners.
- Nothing calls `mc_example.py`, `MotionControl`, `direct_move`, `normal_navi` or other motion APIs.

## Validation

| Check | Result |
| --- | --- |
| `bash -n` (host script and extracted container script) | pass |
| shellcheck (via `shellcheck-py` in WSL Ubuntu) | only 2 × SC2015 info, harmless (`ok`/`info` always succeed) |
| Full flow with mocked `docker`/`nmcli`/`sudo`/`ip`/`ping` under `script` (pty), 2 people | pass: summary P3/P5/P6/P8 OK, CSV with 2 rows, tarball with outputs + log + CSV + summary, `nmcli con add/up`, `docker run -d`, `exec -d run_app`, stop, `docker stop` all called |
| Failure path (sudo rejected) | pass: `STOPPED at step P0`, fix printed, results tarball still written |
| Container steps run for real in WSL (not 22.04): `p71` clone + pull, `counts`, `loglines`, `logfrom`, `app_running`, `stop`, `p53` without GDK | pass (expected error for `p53`) |
| Not run: real robot, real `nmcli`, real Docker, `p51`/`p52`/`p61`/`p72`/`p73`/`run_app` in `ubuntu:22.04` | **not tested.** Docker Desktop was off and no robot was available |

## Risks / open points

- **First real run is untested.** The likely weak spots:
  - `pip install -r requirements.txt` pins `numpy==2.5.3`, which probably has no wheel for Python 3.10 (Ubuntu 22.04).
    The fallback list from the guide is then used. This is expected.
  - `torch==2.14.0` on the CPU index for cp310: an unpinned CPU torch is the fallback.
  - The GDK `install.sh` may ask questions. Its stdin is `/dev/null`, so a prompt would fail instead of hanging.
    Check this on the first run.
- Raw GitHub URLs are cached for up to ~5 min after a push.
- The script needs the desktop session for `xdg-open`. Without one it prints the URL to open by hand.
- Two lab workers starting the script at the same time would share one container and port. This is not handled.
- The guide is a file outside the repo. A copy is not stored in the repo.

## Commit / push

See the git log on `main` (commit "Lab PC: one-command script for the G2 shirt-color lab guide"). Pushed to `origin/main`
at the user's request.
