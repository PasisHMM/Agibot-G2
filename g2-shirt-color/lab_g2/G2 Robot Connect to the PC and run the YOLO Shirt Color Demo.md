# G2 robot: connect to the lab PC and run the YOLO shirt-color demo

Version 3 · Dec 17, 2026 (v2: Dec 16, first version: Dec 6) · @Виктор

## What changed in version 3: the robot talks as "Packman" with the local Llama

- The program now uses the **local Llama** on this PC (Ollama, `llama3.3:70b`) for the conversation. New step
  **P8.0** checks that Llama is running. If it is not, greetings and "How was your day?" still work and other
  questions get a short "Sorry, I can't answer that right now."
- After `my name is Anna` (P8.5) the robot answers with one of three Packman greetings, for example
  *Hello, Anna, nice to meet you! My name is Packman! I like your blue t-shirt!*
- On the web page you can talk freely: `How was your day?`, `What color is my shirt?`, `Who is Donald Trump?`,
  `Tell me a joke.` The script asks for the real shirt color only for greetings and clothing questions.
- To get the old fixed sentence only: put `G2_DIALOGUE=template ` in front of the command.
- **Testing a branch** (before it is merged): download the script from the branch and tell it the branch, e.g.
  ```bash
  G2_BRANCH=feature/packman-dialogue bash <(curl -fsSL https://raw.githubusercontent.com/PasisHMM/Agibot-G2/feature/packman-dialogue/g2-shirt-color/lab_g2/g2_demo.sh)
  ```

## What changed in version 2

The lab runs on Dec 7 and Dec 16 stopped at **P6.1 (camera test)**, although the camera works: a real 640 × 400 JPEG picture arrived from the robot's head. The test itself was wrong, and the script is fixed now.

| What | Before | Now |
| --- | --- | --- |
| P6.1 camera test | Released the robot library (`gdk_release()`) with the camera still open. The library then crashed (`std::system_error: Invalid argument`) and the `CAMERA OK` line was lost. | Closes the camera first (`close_camera()`), then releases the library, as the GDK documentation requires. The `CAMERA OK` line is printed at once. If the library still crashes when it closes, the script only warns and continues. |
| `XML_SetHashSalt16Bytes` error (P5.3) | Fixed by hand in the container; the fix was not in the script. | The script finds the error itself and uses the PC's own `libexpat` for the robot-library programs only (`LD_PRELOAD`). It does not change `env.sh`. This is the workaround recommended by our AgiBot partner. |
| `ip` / `ifconfig` missing in the container (P5.1) | Warning from the robot library. | P5.1 installs `iproute2` and `net-tools`. |
| YOLO / PyTorch / OpenCV next to the robot library (P7.2) | Not tested together. | P7.2 also checks that the robot library and YOLO, PyTorch and OpenCV load together, in both orders (tests T03–T05). |
| Camera test output | Only one filtered line. | The full output is saved in `~/g2_lab_results/camera_test_<time>.txt` and is part of the results file. |

> ⚠️ **Do not delete or recreate the container `g2dev`.** It already has the robot library and the packages. Recreating it means the long first-time install again.
>
> ⚠️ **Do not use an old copy `~/g2_demo.sh`.** It contains hand edits from Dec 7. Always paste the one-line command below: it downloads the newest script. To be sure, rename the old copy once: `mv ~/g2_demo.sh ~/g2_demo_old_dec7.sh`

## What this guide does

You will connect the AgiBot G2 humanoid robot to the lab PC with a network cable, and then run our program on the PC. The program takes pictures from the robot's head camera, finds people with a YOLO model, and says which color their shirt is. You see the result in a web browser on the PC.

**This guide never moves the robot.** It only reads the camera. You do not need to know anything about the project to follow it.

You need:

- the G2 robot, charged and switched on
- the lab PC (Dell Precision, Linux) and its keyboard/screen
- one Ethernet (network) cable
- the PC user password (for `sudo`)
- about 45 minutes the first time, 5 minutes later on

## ⭐ Fast way: one command (use this)

A script does all the computer steps for you. It stops and tells you when **you** have to do something.

1. Switch the robot on and wait until the face screen is on and the tablet shows the home screen.
2. On the lab PC press **Ctrl+Alt+T** to open a terminal. The prompt must look like `sf@Precision-5860-Tower:~$`.
3. Copy this whole line, paste it with **Ctrl+Shift+V**, press **Enter**:

```bash
bash <(curl -fsSL https://raw.githubusercontent.com/PasisHMM/Agibot-G2/main/g2-shirt-color/lab_g2/g2_demo.sh || wget -qO- https://raw.githubusercontent.com/PasisHMM/Agibot-G2/main/g2-shirt-color/lab_g2/g2_demo.sh)
```

4. Answer the questions in the terminal. Yellow lines with 👤 are for you:

| The script asks | You do |
| --- | --- |
| Safety (P0.1–P0.4) | Check the 4 points, type `y`, Enter |
| PC password | Type the PC password, Enter (nothing appears while typing: normal) |
| P1.1 Cable | Plug the cable into the robot's **Debug** port and into the back of the PC, Enter |
| P2.1 Number of the card | Only if it asks: type the number it shows, Enter |
| P8.3 Live picture | A browser opens by itself. Do you see the robot's camera picture? Enter (= yes) |
| P8.4 Name | Type the name of the person (or just Enter = Anna). The person stands 1–3 m in front of the robot, facing its head. Enter |
| P8.6 Correct color? | Read the robot's sentence. Is the color right? `y` or `n`, Enter |
| P10.2 Real color | Type the real shirt color (one word), Enter |
| Next person | Type the next name, or `q` when you are finished |
| Finish? | Enter (= yes): the script stops the program and saves the results |
| P9.3 | Unplug the cable. The robot can be switched off as usual |

5. At the end the script prints `Finished. Send ~/g2_lab_results/G2_results_<time>.tar.gz to the project team.` Send that one file to the team. It contains everything from "What to send back" below.

**The first time** the script installs software (about 45 minutes, needs internet). **Later times** it skips what is already installed (about 2 minutes). Always use the same line.

**If the script stops** it prints a red `STOPPED at step P…`, the error and a yellow `What to do:`. Do that, then paste the same line again: it continues where it can. It still saves a results file. If you do not know what to do: send the results file to the team.

Other useful lines (paste the same command and add the word after the closing bracket):

| Add at the end | Does |
| --- | --- |
| `--stop` | Stop a program that is still running, save the results, stop the container |
| `--no-pull` | Do not update our code from GitHub |

You only need the rest of this guide if the script cannot be used. It shows the same steps by hand. Do the parts in order and stop at the first thing that does not match the ✅ checkpoint.

**Where each command is typed.** Look at the text in front of the cursor (the "prompt"):

| Mark | Where | Prompt looks like |
| --- | --- | --- |
| 🖥️ | Lab PC, normal terminal | `sf@Precision-5860-Tower:~$` |
| 📦 | Inside our work container on the PC (Part 4) | `root@Precision-5860-Tower:/#` |
| 🤖 | On the robot itself (only Part 3, optional) | `agi@...:~$` |

To open a terminal on the PC: press **Ctrl+Alt+T**. To paste into a terminal: **Ctrl+Shift+V**. Copy each command block exactly, then press Enter.

> ⚠️ The PC also has a simulator container called `geniesim3`. It is **not** used here. If a terminal shows `isaac-sim@...`, close it and open a new one.

## Step types: manual vs. script

Every step in this guide has an ID (for example **P2.2**) and one of three tags:

| Tag | Meaning |
| --- | --- |
| 👤 **MANUAL** | A person must do it: physical work (cable, standing in front of the robot), safety, or judging with their own eyes. No script can do this. |
| ⚙️ **SCRIPT** | Can be one or more command lines. A script can do it and check the result by itself. |
| ⚙️👤 **SCRIPT + PERSON** | A script can run it, but a person has to type something once (the `sudo` password) or confirm. |

In the step overview, **Once** = only the first time on this PC, **Every** = every session.

## Step overview

The last column says how the script `g2_demo.sh` checks each step (source: [`g2-shirt-color/lab_g2/`](https://github.com/PasisHMM/Agibot-G2/tree/main/g2-shirt-color/lab_g2) on GitHub).

| ID | Type | Where | When | What | How the script checks it |
| --- | --- | --- | --- | --- | --- |
| P0.1 | 👤 MANUAL | robot | Every | Robot on and fully booted | Indirect only: P3.1 ping works |
| P0.2 | 👤 MANUAL | lab | Every | Nobody in reach of the arms, one person at the emergency stop | — (script must ask the person to confirm) |
| P0.3 | 👤 MANUAL | — | Every | Rule: never run examples that move the robot | Script must never call `mc_example.py`, `MotionControl`, `direct_move`, `normal_navi` |
| P0.4 | 👤 MANUAL | robot | Every | Grasp demo is not running on the robot | Not yet: process name on the robot unknown. Person confirms |
| P1.1 | 👤 MANUAL | robot + PC | Every | Plug cable into the robot's **Debug** port and the PC | — |
| P1.2 | ⚙️ SCRIPT | 🖥️ | Every | Cable link is up | `cat /sys/class/net/<IF>/carrier` = `1` |
| P2.1 | ⚙️ SCRIPT | 🖥️ | Once | Find the Ethernet card name | `nmcli -t -f DEVICE,TYPE device status`, keep `ethernet` with carrier 1. None or several → stop, ask the person |
| P2.2 | ⚙️👤 SCRIPT + PERSON | 🖥️ | Once | Create and activate `g2-debug` (10.42.1.50/24) | Needs `sudo` password. Skip create if `nmcli con show g2-debug` exists; then `nmcli con up`. Check `ip -4 addr show <IF>` has 10.42.1.50 |
| P3.1 | ⚙️ SCRIPT | 🖥️ | Every | Ping the robot | `ping -c 3 -W 2 10.42.1.101`, exit code 0 |
| P3.2 | ⚙️ SCRIPT (optional) | 🖥️→🤖 | Optional | SSH login test | The script does not log in. It only reports whether the robot's SSH port 22 is open (information, not an error) |
| P4.1 | ⚙️ SCRIPT | 🖥️ | Once | Create container `g2dev` (Ubuntu 22.04, host network, mount `~/g2_code`) | Skip if `docker ps -a --format '{{.Names}}'` lists `g2dev`. A script should create it detached (no `-it`) and use `docker exec` |
| P4.2 | ⚙️ SCRIPT | 🖥️ | Every | Start container | `docker inspect -f '{{.State.Running}}' g2dev` = `true` |
| P5.1 | ⚙️ SCRIPT | 📦 | Once | apt tools (also `iproute2`, `net-tools`, `libexpat1`) + `protobuf==5.28.3` + ping from container | ping exit code 0 inside the container |
| P5.2 | ⚙️ SCRIPT | 📦 | Once | Install GDK from the robot (`install.sh`) | Skip if `~/.cache/agibot/app/env.sh` exists |
| P5.3 | ⚙️ SCRIPT | 📦 | Every | Load GDK and import test (T01). On `XML_SetHashSalt16Bytes` it uses the system `libexpat` via `LD_PRELOAD` | Output contains `GDK OK` |
| P6.1 | ⚙️ SCRIPT | 📦 | Every | Camera test, reads 1 frame (T02): `gdk_init` → `Camera()` → read → `close_camera()` → `gdk_release()` | A line that starts with `CAMERA OK`. `NO IMAGE` → wait 30 s, retry once, then stop. A crash while closing only gives a warning |
| P7.1 | ⚙️ SCRIPT | 📦 | Once / Every | Clone repo (once), `git pull` (every) | Folder exists, `git pull` exit code 0 |
| P7.2 | ⚙️ SCRIPT | 📦 | Once + Every | pip install torch CPU + requirements (fallback on failure); then GDK + OpenCV + PyTorch + YOLO load test (T03–T05) | `import ultralytics, cv2, torch` works, and with the GDK loaded `import agibot_gdk, torch, cv2, ultralytics` works in both orders |
| P7.3 | ⚙️ SCRIPT | 📦 | Once | Download YOLO model | File `models/yolov8n-pose.pt` exists |
| P8.0 | ⚙️ SCRIPT | 🖥️ | Every | Is the local Llama (Ollama, model `llama3.3:70b`) running? | `curl localhost:11434/api/tags` lists the model; otherwise a warning, the demo continues |
| P8.1 | ⚙️ SCRIPT | 📦 | Every | Start `g2_app.py --dialogue llama` (long-running) | Log line `ready.`; `curl -s localhost:5001/result` answers |
| P8.2 | ⚙️ SCRIPT | 🖥️ | Every | Open the browser page | `xdg-open http://localhost:5001` (needs the desktop session) |
| P8.3 | 👤 MANUAL | 🖥️ | Every | Look: is the live robot picture visible? | — |
| P8.4 | 👤 MANUAL | lab | Every | A person stands 1–3 m in front of the robot | — (script waits for the person to confirm) |
| P8.5 | ⚙️ SCRIPT | 🖥️ | Every | Trigger the analysis ("my name is Anna") | `POST /trigger`, then log line `ROBOT: ...` or new entry in `/result` |
| P8.6 | 👤 MANUAL | lab | Every | Is the named color correct? | The script asks `y`/`n` and writes the answer to `colors_<time>.csv` |
| P8.7 | ⚙️ SCRIPT | 📦 | Every | Results saved | New line in `outputs/app/results.jsonl`, new `*_trigger.jpg` |
| P9.1 | ⚙️ SCRIPT | 📦 | Every | Stop the program | `pkill -INT -f g2_app.py` in the container; port 5001 closed |
| P9.2 | ⚙️ SCRIPT | 🖥️ | Every | Leave / stop the container (optional) | `docker stop g2dev` |
| P9.3 | 👤 MANUAL | robot + PC | Every | Unplug cable, switch robot off as usual | — |
| P10.1 | ⚙️ SCRIPT | 🖥️ | Every | Collect results + logs for the team | Archive of `outputs/app/` + the script's log |
| P10.2 | 👤 MANUAL | — | Every | Write down the real shirt colors | The script asks for the real color after each answer, also for answers asked on the web page, and writes it to `colors_<time>.csv` (column `asked_from` = `script` or `web`) |

**How the script works (for the project team):**

- Container: `docker run -d ... ubuntu:22.04 sleep infinity`, then one `docker exec g2dev bash /tmp/g2lab.sh <step>` per step. The script writes `/tmp/g2lab.sh` into the container on every run. Every GDK/app step runs `source ~/.cache/agibot/app/env.sh` itself. If Python then fails with `XML_SetHashSalt16Bytes`, that step sets `LD_PRELOAD=/usr/lib/x86_64-linux-gnu/libexpat.so.1` for its own Python process only. `env.sh` is never changed.
- Every "Once" step checks first and skips if done, so the same command works the first time and every later time.
- It stops at the first failed check, prints the step ID, the error and the fix from the troubleshooting table, and still saves the results.
- 👤 MANUAL steps: it prints the instruction and waits for Enter or `y`. It never skips them. P0.1–P0.4 must be confirmed with `y` (default is no).
- `sudo` is used for `nmcli` (P2.2). It is also used for `docker` if the user is not in the `docker` group. The password is asked once at the start.
- P8.1: `g2_app.py` runs with `docker exec -d`, stdin closed (the terminal input thread just ends), output in `outputs/app/app_<time>.log`. The script waits up to 90 s for `ready.`.
- P8.5: `POST http://localhost:5001/trigger` with `{"text":"my name is <name>"}`. The answer is the next `ROBOT:` line in the log.
- P9.1: `pkill -INT -f g2_app.py` (the app releases the GDK), then checks that port 5001 is closed. Ctrl+C in the script also stops the program and saves the results.
- Internet is needed for P4.1, P5.1, P7.1, P7.2 and P7.3 the first time. The robot must be reachable for P5.2 (installs from `http://10.42.1.101:8849`).
- It never calls anything that moves the robot (see P0.3).

# Manual way (only if the script cannot be used)

## Part 0. Safety

- **P0.1** 👤 MANUAL — The robot is switched on and fully started: the face screen is on, and the tablet shows the home screen.
- **P0.2** 👤 MANUAL — Nobody stands within reach of the arms. One person stays next to the **emergency stop** button.
- **P0.3** 👤 MANUAL (rule) — Do not run any other example programs from the robot (for example `mc_example.py`). They move the arms.
- **P0.4** 👤 MANUAL — The robot's own "grasp demo" must not be running at the same time. If you are not sure, ask the project team.

## Part 1. Plug in the cable

**P1.1** 👤 MANUAL

1. Open the robot's interface panel.
2. Plug the cable into the port labelled **Debug**.
3. Plug the other end into the network port at the back of the lab PC.

**P1.2** ⚙️ SCRIPT (a person can also just look) — ✅ The small lights at both network ports start to blink.

## Part 2. Give the PC a fixed address (one time only)

The robot always has the address **10.42.1.101** on its Debug port. The PC must have an address between 10.42.1.10 and 10.42.1.99. We use **10.42.1.50**.

> If someone already did this part on this PC, run only `sudo nmcli con up g2-debug` and go to Part 3.

**P2.1** ⚙️ SCRIPT · 🖥️ — Find the name of the PC's network card:

```bash
nmcli device status
```

✅ One line has `ethernet` in the TYPE column, for example `enp5s0`. Write the name down. If there are several, unplug and replug the cable: the right one changes its STATE.

**P2.2** ⚙️👤 SCRIPT + PERSON (sudo password) · 🖥️ — Create the connection. Replace `enp5s0` with your name from P2.1:

```bash
sudo nmcli con add type ethernet ifname enp5s0 con-name g2-debug \
  ipv4.method manual ipv4.addresses 10.42.1.50/24 ipv6.method disabled
sudo nmcli con up g2-debug
```

✅ The answer says `Connection successfully activated` (German: `Verbindung wurde erfolgreich aktiviert`).

Do not add a gateway. The PC keeps its normal internet through the other network.

## Part 3. Check the connection

**P3.1** ⚙️ SCRIPT · 🖥️

```bash
ping -c 3 10.42.1.101
```

✅ Three reply lines and `0% packet loss`.

**P3.2 (optional)** ⚙️ SCRIPT · 🖥️ — Log in to the robot, just to see that it answers:

```bash
ssh agi@10.42.1.101
```

- First time only: it asks `Are you sure you want to continue connecting (yes/no)?` → type `yes`.
- Password: **`1`**. Nothing appears while you type. That is normal.

✅ The prompt changes to `agi@...`. Type `exit` to go back to the PC.

## Part 4. Open the work container

We run our program in a separate, clean Ubuntu 22.04 "container" on the PC. The robot maker's software needs exactly this Ubuntu version. Nothing in it can harm the PC or the robot.

**P4.1** ⚙️ SCRIPT · 🖥️ · first time only

```bash
mkdir -p ~/g2_code
docker run -it --name g2dev --network host -v ~/g2_code:/root/g2_code ubuntu:22.04 bash
```

**P4.2** ⚙️ SCRIPT · 🖥️ · every later time

```bash
docker start -ai g2dev
```

✅ The prompt changes to `root@Precision-5860-Tower:/#`. You are now inside the container (📦).

If the first command says `Conflict. The container name "/g2dev" is already in use`, the container already exists. Use `docker start -ai g2dev` instead.

## Part 5. Install the robot software in the container (one time only)

**P5.1** ⚙️ SCRIPT · 📦 — Basic tools (takes a few minutes):

```bash
apt-get update
apt-get install -y curl git python3 python3-pip iputils-ping iproute2 net-tools libexpat1 libgl1 libglib2.0-0
pip install protobuf==5.28.3
ping -c 3 10.42.1.101
```

✅ The ping works from inside the container too.

**P5.2** ⚙️ SCRIPT · 📦 — Install the robot's developer kit ("GDK"). It is downloaded directly from the robot:

```bash
curl -sSL http://10.42.1.101:8849/install.sh | bash
```

**P5.3** ⚙️ SCRIPT · 📦 — Load it and test it:

```bash
source ~/.cache/agibot/app/env.sh
python3 -c "import agibot_gdk; print('GDK OK')"
```

✅ It prints `GDK OK`.

If it prints `undefined symbol: XML_SetHashSalt16Bytes` instead, the robot library brings an old `libexpat`. Use the PC's own one for this Python process (do **not** write this into `env.sh`):

```bash
LD_PRELOAD=/usr/lib/x86_64-linux-gnu/libexpat.so.1 python3 -c "import agibot_gdk; print('GDK OK')"
```

✅ It prints `GDK OK`. From now on, put `LD_PRELOAD=/usr/lib/x86_64-linux-gnu/libexpat.so.1 ` in front of every `python3` command in this container (P6.1, P8.1).

## Part 6. Camera test (reads one picture, moves nothing)

**P6.1** ⚙️ SCRIPT · 📦 — Copy this **one** line (one line, so nothing can lose its indentation when pasted):

```bash
source ~/.cache/agibot/app/env.sh
python3 -u -c "import time, agibot_gdk as g; g.gdk_init(); c = g.Camera(); time.sleep(3); i = c.get_latest_image(g.CameraType.kHeadColor, 1000.0); print('NO IMAGE' if i is None else f'CAMERA OK: {i.width} x {i.height}, {i.size} bytes', flush=True); c.close_camera(); g.gdk_release(); print('GDK closed')"
```

✅ It prints `CAMERA OK: 640 x 400, ... bytes` and then `GDK closed`. The robot's head camera reaches the PC.

- The order matters: first `close_camera()`, then `gdk_release()`. The other way round the robot library crashes with `terminate called ... std::system_error ... Invalid argument`.
- If you see `CAMERA OK` but then still that crash instead of `GDK closed`: the camera works, you can continue with Part 7. Write the crash down for the team.
- If P5.3 needed `LD_PRELOAD`, put `LD_PRELOAD=/usr/lib/x86_64-linux-gnu/libexpat.so.1 ` in front of `python3`.

## Part 7. Get our program and the YOLO model (one time only)

**P7.1** ⚙️ SCRIPT · 📦 — Download the project code:

```bash
cd /root/g2_code
git clone https://github.com/PasisHMM/Agibot-G2.git
cd Agibot-G2/g2-shirt-color
```

**P7.2** ⚙️ SCRIPT · 📦 — Install the Python packages (5–15 minutes, needs internet):

```bash
pip install torch==2.14.0 torchvision==0.29.0 --index-url https://download.pytorch.org/whl/cpu
pip install -r requirements.txt
```

If the second command stops with `No matching distribution found`, run this instead and continue:

```bash
pip install ultralytics==8.4.145 opencv-python pyyaml lap
```

Then check that the robot library and the AI libraries load **together** (tests T03–T05, both orders):

```bash
source ~/.cache/agibot/app/env.sh
python3 -c "import agibot_gdk, cv2" && python3 -c "import agibot_gdk, torch" && python3 -c "import agibot_gdk, torch, cv2, ultralytics" && python3 -c "import torch, cv2, ultralytics, agibot_gdk" && echo "T03-T05 OK"
```

✅ It prints `T03-T05 OK`. If not: try again with `LD_PRELOAD=/usr/lib/x86_64-linux-gnu/libexpat.so.1 ` in front of each `python3`. If it still fails, do not change anything and send the error to the team.

**P7.3** ⚙️ SCRIPT · 📦 — Download the YOLO model file:

```bash
python3 scripts/download_models.py
```

✅ It reports that `yolov8n-pose.pt` was saved in the `models` folder.

## Part 8. Run the shirt-color demo

**P8.1** ⚙️ SCRIPT · 📦 — Start the program:

```bash
source ~/.cache/agibot/app/env.sh
cd /root/g2_code/Agibot-G2/g2-shirt-color
python3 g2_app.py --source g2 --tts print --asr none
```

(If P5.3 needed it: `LD_PRELOAD=/usr/lib/x86_64-linux-gnu/libexpat.so.1 python3 g2_app.py --source g2 --tts print --asr none`.)

- `--source g2` = use the robot's head camera.
- `--tts print` = write the answer as text (the robot does not speak).
- `--asr none` = do not listen to the microphone.

✅ After about 10 seconds the terminal shows start-up lines ending with `ready.` and no error. Leave this terminal open.

**P8.2** ⚙️ SCRIPT · 🖥️ — Open Firefox on the PC and go to:

```
http://localhost:5001
```

**P8.3** 👤 MANUAL — ✅ You see the live camera picture from the robot's head. People get a box, dots on the body and a color label.

**P8.4** 👤 MANUAL — Stand 1 to 3 m in front of the robot, facing its head.

**P8.5** ⚙️ SCRIPT (a person can also do it) — On the web page, type `my name is Anna` in the text box and click **Trigger**. (You can also type the same line in the terminal and press Enter.)

**P8.6** 👤 MANUAL — ✅ After 1–2 seconds a sentence appears, for example: *Hello Anna, nice to meet you! You have a nice blue t-shirt.* (the garment word is t-shirt, long-sleeved top, sleeveless top, jacket, or just top when unsure). Check: is that really the color? The color question in the script is about the color only.

**P8.7** ⚙️ SCRIPT — Results are saved on the PC in `~/g2_code/Agibot-G2/g2-shirt-color/outputs/app/`: `results.jsonl` (one line per answer) and a picture `*_trigger.jpg` for each answer.

## Part 9. Stop and disconnect

- **P9.1** ⚙️ SCRIPT · 📦 — In the terminal where the program runs: press **Ctrl+C**.
- **P9.2** ⚙️ SCRIPT · 📦 — Type `exit` to leave the container. The prompt goes back to `sf@...`.
- **P9.3** 👤 MANUAL — Unplug the cable. The robot can be switched off as usual.

**Next time (quick start):** use the one-line command from "⭐ Fast way" at the top. By hand it is:

```bash
# 👤 P0.1–P1.1: robot on, safety, cable in
# 🖥️ ⚙️
sudo nmcli con up g2-debug
ping -c 3 10.42.1.101
docker start -ai g2dev
# 📦 ⚙️
source ~/.cache/agibot/app/env.sh
cd /root/g2_code/Agibot-G2/g2-shirt-color
git pull
python3 g2_app.py --source g2 --tts print --asr none
# 🖥️ Firefox: http://localhost:5001
# 👤 P8.3–P8.6: look, stand in front, trigger, check the color
```

## Troubleshooting

| What you see | Fix type | What to do |
| --- | --- | --- |
| Script: red `STOPPED at step P…` | 👤 MANUAL | Do what the yellow `What to do:` line says, then paste the same command again. |
| Script: `do not start this script with sudo` / `you are inside a container` | 👤 MANUAL | Close the terminal, open a new one with Ctrl+Alt+T (prompt `sf@...`), paste the command without `sudo`. |
| Script: `no network card sees the robot cable` | 👤 MANUAL | Cable in the robot's **Debug** port and in the PC? Robot on? Paste the command again. |
| A program is still running after the script was closed | ⚙️ SCRIPT | Paste the command again with ` --stop` added at the very end. |
| `Destination Host Unreachable` on ping | 👤 MANUAL | Cable in the wrong port (must be **Debug**), or wrong card name in Part 2. Run `nmcli device status` again. |
| `Connection activation failed` in Part 2 | ⚙️👤 SCRIPT + PERSON | Wrong card name. Run `sudo nmcli con delete g2-debug` and repeat P2.2. |
| ssh: `Connection refused` | 👤 MANUAL (wait) | The robot is still starting. Wait 1–2 minutes. A script can retry. |
| ssh: `REMOTE HOST IDENTIFICATION HAS CHANGED` | ⚙️ SCRIPT | 🖥️ `ssh-keygen -R 10.42.1.101`, then try again. |
| `permission denied ... docker.sock` | ⚙️👤 SCRIPT + PERSON | 🖥️ `sudo usermod -aG docker $USER`, then a person must log out and in again. |
| Ping works on the PC but not in the container | ⚙️ SCRIPT | The container was made without `--network host`. 🖥️ `docker rm g2dev`, then redo Parts 4 and 5. |
| `ModuleNotFoundError: agibot_gdk` | ⚙️ SCRIPT | You forgot `source ~/.cache/agibot/app/env.sh` in this terminal. |
| `undefined symbol: XML_SetHashSalt16Bytes` | ⚙️ SCRIPT | The script handles it by itself. By hand: put `LD_PRELOAD=/usr/lib/x86_64-linux-gnu/libexpat.so.1 ` in front of `python3` (see P5.3). Do not write it into `env.sh`. |
| `ip 或 ifconfig` warning / `no ip in 10.42.1.* found` | ⚙️ SCRIPT | `apt-get install -y iproute2 net-tools` in the container (the script's P5.1 does it). |
| P6.1: `WARNING: the picture arrived, but the GDK did not close cleanly` | — | Nothing to do: the camera works and the script continues. The details are in `camera_test_<time>.txt`, which goes to the team with the results. |
| `terminate called ... std::system_error ... Invalid argument` (by hand) | ⚙️ SCRIPT | The robot library was released while the camera was still open. Call `close_camera()` before `gdk_release()` (see P6.1). |
| P7.2: `the robot library (GDK) and YOLO/PyTorch/OpenCV do not load together` | 👤 MANUAL | Do not change anything. Send the results file to the team. |
| `curl ... install.sh` fails | 👤 MANUAL | The robot is not reachable. Go back to Part 3. |
| Camera test prints `NO IMAGE` | ⚙️ SCRIPT, then 👤 | Wait 30 s and run it again. Make sure the grasp demo is not running on the robot (P0.4). If it still fails, contact the team. |
| Script stops at P6.1 with the source line `print("CAMERA OK:" ...` | ⚙️ SCRIPT | You ran an old copy of the script (before Dec 16). Paste the one-line command from "Fast way" again. |
| Web page does not open | ⚙️ SCRIPT | Is the program from P8.1 still running? Use exactly `http://localhost:5001`. |
| Page opens, but no box around you | 👤 MANUAL | Stand 1–3 m away, with shoulders and hips visible, in good light. |
| Anything else | 👤 MANUAL | Copy the last 20 lines of the terminal and send them to the project team. |

## What to send back to the project team

**With the script:** send the one file `~/g2_lab_results/G2_results_<time>.tar.gz`. It contains all of the points below, plus the full camera test output `camera_test_<time>.txt`.

**By hand:**

- **P10.1** ⚙️ SCRIPT — Did Parts 3, 5, 6 and 8 reach their ✅? If not, where did it stop, and the error text. Plus the line printed by the camera test (P6.1), and 2–3 `*_trigger.jpg` pictures and `results.jsonl` from `outputs/app/`.
- **P10.2** 👤 MANUAL — Which shirt colors the people really wore, so we can compare.
