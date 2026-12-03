# Lab computer tutorial: G2 Shirt Color in Isaac Sim, step by step

Follow this on the **lab computer**: a Linux PC with an NVIDIA GPU and the Genie Sim `geniesim3` image.
Do the parts in order. Every part ends with a **checkpoint**: only continue when it looks as described.

How long it takes:

- Parts 0–2: about 15 min.
- Part 3: the first Isaac Sim start builds the shader cache, which takes **5–15 min**. Later starts take about 1 min.
- Parts 4–5: about 15 min.

Each command is marked with where it runs:

- **HOST**: a normal terminal on the lab computer.
- **CONTAINER**: a terminal inside the Genie Sim container, opened with `geniesim docker5.1 into`.

Paths used below:

- **Your Genie Sim folder**: the one where you normally run `geniesim ...` (for example
  `~/geniesim_workspace/genie_sim`). Part 2 needs it once; after that the scripts remember it.
  Type the real path; the `<...>` brackets are not part of the command.
- `~/Agibot-G2`: our repository.
- **`$G2SC`**: where our code and results end up on the HOST. Part 2 sets it automatically.

---

## Part 0: Check the computer (HOST)

```bash
nvidia-smi                                   # GPU and driver visible
docker --version
docker images | grep -i geniesim             # expect a line with geniesim3
which geniesim                               # the Genie Sim CLI
curl -sI https://omniverse-content-production.s3-us-west-2.amazonaws.com | head -1   # internet: expect HTTP/...
```

✅ **Checkpoint:**

- `nvidia-smi` shows the GPU.
- The `geniesim3` image exists.
- `geniesim` is found.
- The `curl` line prints an `HTTP/` status.

❌ No internet: the human characters cannot be downloaded. Use the photo-billboard variant in Part 3,
option B. The Python packages in Part 4 also need internet once.

## Part 1: Get our code (HOST)

```bash
git clone https://github.com/PasisHMM/Agibot-G2.git ~/Agibot-G2        # or: cd ~/Agibot-G2 && git pull
python3 ~/Agibot-G2/g2-shirt-color/scripts/download_models.py --all    # YOLO weights, checks SHA-256
```

✅ **Checkpoint:** `download_models.py` prints `OK   yolov8n-pose.pt` and `OK   yolov8s-pose.pt`.

## Part 2: Start the Genie Sim container and copy our code into it (HOST)

```bash
cd ~/geniesim_workspace/genie_sim            # <- YOUR Genie Sim folder (type your real path)
geniesim docker5.1 up --headless
docker ps --format '{{.Names}}'              # expect: geniesim3
bash ~/Agibot-G2/g2-shirt-color/sim/copy_to_container.sh geniesim3
G2SC=$(cat ~/Agibot-G2/g2-shirt-color/sim/.genie_path)/g2sc && echo $G2SC
```

`copy_to_container.sh` does the following:

- asks Docker which host folder the container sees as `/workspace`;
- copies our code there into a new folder `g2sc`. No AgiBot file is changed;
- checks that the container really sees `/workspace/g2sc`.

Expected output:

```
[host] container geniesim3 mounts /home/<you>/.../genie_sim at /workspace
[host] genie_sim version: 3.5.0
[host] OK: /workspace/g2sc is visible inside the container
[host] results will appear in: /home/<you>/.../genie_sim/g2sc/outputs
```

✅ **Checkpoint:**

- The script prints `OK: /workspace/g2sc is visible inside the container`.
- Write down the Genie Sim version.

`$G2SC` is only set in **this** terminal. In a new terminal, run the `G2SC=...` line again.

## Part 2B: Simplest way, everything inside the container (no host steps)

Use this if your terminal is already **inside** the container (prompt `isaac-sim@...:/workspace$`), or if
switching between host and container is confusing. The container has internet, so it can fetch our
code itself. The folder `/workspace/Agibot-G2` is also visible on the host, inside your Genie Sim folder.

```bash
cd /workspace
git clone https://github.com/PasisHMM/Agibot-G2.git || (cd Agibot-G2 && git pull)
# no git in the container?  curl -L https://github.com/PasisHMM/Agibot-G2/archive/refs/heads/main.tar.gz | tar xz && mv Agibot-G2-main Agibot-G2
cd /workspace/Agibot-G2/g2-shirt-color
omni_python scripts/download_models.py --all
ls sim/spawn_people_publish.py
```

✅ **Checkpoint:** two `OK` lines, and `ls` prints `sim/spawn_people_publish.py`.

From now on, **wherever the tutorial says `cd /workspace/g2sc`, use `cd /workspace/Agibot-G2/g2-shirt-color`**.
On the host, the results are in `<your Genie Sim folder>/Agibot-G2/g2-shirt-color/outputs/`.
For Part 5, skip `run_sim.sh` and run this inside the container instead: `bash sim/in_container.sh 120`.

## Part 3: First render test, no ROS (CONTAINER)

This checks the most uncertain part first: are the people rendered, and do they look right?

First open a terminal **inside** the container. Run this on the **HOST** (prompt `you@...`), not in a
terminal that is already inside the container:

```bash
cd "$(cat ~/Agibot-G2/g2-shirt-color/sim/.genie_path)" && geniesim docker5.1 into
```

The prompt changes to `isaac-sim@...:/workspace$`. You are now INSIDE the container. Run:

```bash
cd /workspace/g2sc
ls sim/spawn_people_publish.py     # must print the file name; if "No such file": exit, repeat Part 2
bash sim/omni_run.sh sim/spawn_people_publish.py --headless --no-ros --save-every 30 --frames 400     --out outputs/sim_frames --kit-dir /workspace/.kit
```

The first start can take 5–15 min with little output; that is the shader cache. At the end, look for these lines:

```
[g2sc-sim] kit 107.x ..., assets root https://...Assets/Isaac/5.1
[g2sc-sim] robot /geniesim_assets/robot/G2_omnipicker/robot_fix.usda at /genie
[g2sc-sim] robot bbox min (...) max (...)
[g2sc-sim] virtual G2 head camera at x=0.3 z=1.45 m, pitch 12.0 deg down, 640x400
[g2sc-sim] person 0: male_adult_construction_03.usd at (1.3, 0.25), height 1.9x m, recolored 3 of 8 meshes
[g2sc-sim] person 1: female_adult_police_02.usd at (2.3, -0.75), height 1.8x m, recolored 3 of 9 meshes
[g2sc-sim] person 2: male_adult_medical_01.usd at (3.3, 0.8), height 1.9x m, recolored 2 of 7 meshes
[g2sc-sim] running (frames=400, save_every=30, out=outputs/sim_frames)
[g2sc-sim] done: 400 frames, 11 PNGs in outputs/sim_frames
```

Now open the pictures on the **HOST**, in a second normal terminal or the file manager:

```bash
xdg-open $G2SC/outputs/sim_frames/      # sim_000060.png, sim_000090.png, ...
```

✅ **Checkpoint:** look at one of the later PNGs and check the table.

| What you see | What to do |
|---|---|
| 3 people, front view: **red** (near), **blue**, **green** (far) upper clothing, normal colors | ✅ go to Part 4 |
| People seen **from behind** or from the side | run again with `--char-forward -x` (then `+y`, then `-y`) until they face the camera. Write the value down, Part 5 needs it |
| People in a **T-pose** (arms straight out) | acceptable for now; continue with Part 4 and see whether YOLO still detects them |
| Image completely **black** or `empty annotator buffer` | run again with `--warmup 200 --frames 600`. Still black: see Troubleshooting |
| `done: 0 frames` and `vkCreateInstance failed` in the output | the container cannot use the GPU for rendering. Start it with the `geniesim` CLI as in Part 2 (it passes the needed GPU options) |
| `person i: could not load any of ...` | run `bash sim/omni_run.sh sim/spawn_people_publish.py --headless --list-characters --kit-dir /workspace/.kit`, then use option B or ask me with that list |
| Part of the **robot** covers the picture | add `--cam-x 0.5` (moves the virtual camera further forward) |

**Option B, photo billboards** (fallback when no characters are available). Real photos stand on
upright panels at 1, 2 and 3 m. Put 1–3 photos of people into `$G2SC/data/` on the HOST, then
in the CONTAINER run:

```bash
bash sim/omni_run.sh sim/spawn_people_publish.py --headless --no-ros --save-every 30 --frames 400 \
    --out outputs/sim_frames --kit-dir /workspace/.kit \
    --people billboard --billboard data/p1.jpg,data/p2.jpg,data/p3.jpg
```

## Part 3B: See the scene in the Isaac Sim window (optional)

There are two ways to look at the scene yourself.

**Way 1: live window (needs a monitor on the lab computer).**

1. Restart the container with a GUI. On the HOST, in your Genie Sim folder:

   ```bash
   geniesim docker5.1 down
   geniesim docker5.1 up                  # without --headless
   xhost +local:                          # only needed if step 2 says "cannot open display"
   ```

2. Inside the container (`geniesim docker5.1 into`):

   ```bash
   cd /workspace/Agibot-G2/g2-shirt-color
   bash sim/omni_run.sh sim/spawn_people_publish.py --no-ros --kit-dir /workspace/.kit
   ```

   This is the same command without `--headless` and without `--frames`. An Isaac Sim window opens and
   stays open until you close it.

3. In the window:
   - **Stage** panel (right): `/World/Person0..2`, `/genie` (robot) and `/World/G2HeadCam`.
   - Fly around with the mouse: right button + W/A/S/D, scroll to zoom.
   - **See what the robot sees:** at the top left of the viewport, click the camera icon, choose
     **Cameras → G2HeadCam**. To get back to the free camera, choose **Perspective**.

**Way 2: save the scene and open it later.** This works headless too:

```bash
bash sim/omni_run.sh sim/spawn_people_publish.py --headless --no-ros --frames 1 --kit-dir /workspace/.kit --save-usd outputs/g2_people_scene.usda
```

Then open `outputs/g2_people_scene.usda` in the Isaac Sim GUI with **File → Open** (Way 1, step 1, then
start Isaac Sim with `isaacsim` inside the container).

- The file references the robot from `/geniesim_assets/...` and the people from NVIDIA's server.
- So it opens inside the Genie Sim container, with internet.

## Part 4: Analyze the simulated pictures with our module (CONTAINER)

Run this still inside the container, in `/workspace/g2sc`:

```bash
bash sim/setup_venv.sh            # one time, a few minutes, needs internet
.venv-sim/bin/python run_images.py outputs/sim_frames --out outputs/sim_analyzed --name Anna
```

Expected output, one line per picture:

```
[setup_venv] ok: torch 2.x  cuda True | ultralytics 8.4.145
sim_000090.png: 3 person(s), 25 ms  ->  Hello Anna, nice to meet you! You have a nice red shirt.
...
wrote 11 annotated image(s), results.json, results.csv to outputs/sim_analyzed
```

Then on the HOST, look at `$G2SC/outputs/sim_analyzed/*_annotated.jpg`. You should see boxes,
keypoints, a yellow torso outline and color labels.

✅ **Checkpoint:**

- People are detected: the sentence is not "Please step a little closer".
- The colors are about right (red / blue / green).

| Problem | What to do |
|---|---|
| `0 person(s)` everywhere | YOLO does not recognize the characters (for example because of the T-pose). Use option B (billboards) for the demo |
| Detected, but the torso is skipped ("no torso visible") | the characters are too far away or turned sideways. Check `--char-forward` |
| Color names slightly off (e.g. "dark red") | fine: the color names come from the rendered lighting |

## Part 5: Full live demo with ROS 2 (HOST)

This runs everything together: the Isaac Sim camera is published as a ROS 2 topic, our node listens,
and the voice trigger "my name is Anna" is simulated.

Leave the container first by typing `exit`. Then, on the HOST:

```bash
cd ~/Agibot-G2/g2-shirt-color
bash sim/run_sim.sh geniesim3 120
# if you needed a different facing direction in Part 3:
SIM_ARGS="--char-forward -x" bash sim/run_sim.sh geniesim3 120
```

`run_sim.sh` does the following:

- copies the code into the container folder again (same as Part 2); your `.venv-sim` and `outputs` are kept;
- inside the container it starts the scene with ROS 2 publishing on;
- waits for `/genie_sim/head_front_camera_rgb`;
- starts our `ros2_node.py`;
- sends "Hi Genie, my name is Anna";
- runs for 120 s.

Expected output:

```
[g2sc-sim] ROS 2: publishing /genie_sim/head_front_camera_rgb (Rgb)
average rate: 10-30
--- node
[INFO] ... [shirt_color]: ready: image=/genie_sim/head_front_camera_rgb ...
[INFO] ... [shirt_color]: ROBOT: Hello Anna, nice to meet you! You have a nice red shirt.
```

**Optional: talk to it while it runs.** Open a second HOST terminal, then `cd "$(cat ~/Agibot-G2/g2-shirt-color/sim/.genie_path)" && geniesim docker5.1 into`:

```bash
source /opt/ros/jazzy/setup.bash
ros2 topic echo /shirt_color/sentence &
ros2 topic pub --once /shirt_color/utterance std_msgs/msg/String "{data: 'Hello, my name is Max'}"
ros2 service call /shirt_color/trigger std_srvs/srv/Trigger
```

✅ **Checkpoint:**

- There is a line with `ROBOT: Hello Anna ...`.
- Files `*_trigger.jpg` appear in `$G2SC/outputs/sim_run/`.

| Problem | What to do |
|---|---|
| `WARNING: no camera messages seen` | the PNG path still works, so use Parts 3–4 for the demo. Look in `$G2SC/outputs/sim_run/sim.log` for `ROS 2 publishing FAILED` |
| Topic is listed but the node shows no `ROBOT:` line | DDS mismatch. In both container shells run `export RMW_IMPLEMENTATION=rmw_fastrtps_cpp`, then run Part 5 manually (see the "Manual mode" section in `docs/ISAAC_SIM.md`) |
| `no pip available in the container` | the container has no pip for `python3`. Ask me; we can then run the analysis on the laptop instead (copy `outputs/sim_frames` and use `run_images.py` there) |

## Part 5B: ONE-COMMAND DEMO, with people around the robot (CONTAINER) ⭐

This is the recommended way to run the demo. One script starts everything in the right order and checks each step.

- Three people stand **around** the robot, 120° apart:
  - **red**, 1.5 m away;
  - **blue**, 2.0 m away;
  - **green**, 2.5 m away.
- The head camera turns from one person to the next. The robot turns with it.
- The camera stays on each person for 10 s.
- Each time the camera arrives at a person, the script says "Hi Genie, my name is …" to our node and
  prints the robot's answer.

Start the container **with a window** (HOST, in your Genie Sim folder: `geniesim docker5.1 up`, without
`--headless`). Then open a terminal inside it (`geniesim docker5.1 into`, prompt `isaac-sim@...`) and run:

```bash
cd /workspace/Agibot-G2 && git pull
cd g2-shirt-color
bash sim/demo_around.sh
```

What the script does before anything starts:

- checks that you are inside the container;
- checks that Isaac Sim and ROS 2 are there;
- checks our Python environment and the model, and creates them if they are missing;
- checks that the terminal can open a window;
- stops leftovers of an earlier run;
- restarts the ROS 2 daemon.

Then it starts the parts one by one. It waits for each part to really work and stops with a clear
message if one fails:

1. Isaac Sim (the first start can take minutes)
2. the camera topic, which must send images
3. our model, which must print `ready`
4. the live annotated view (`rqt_image_view`, if installed)
5. the greetings

Expected output:

```
[demo] 1/4 starting Isaac Sim: robot + 3 people around it ...
        [g2sc-sim] person 0: male_adult_construction_03.usd at (1.5, 0.0) ...
        [g2sc-sim] robot turns with the camera (physics payload unloaded: [...])
[demo] 2/4 waiting for camera images on /genie_sim/head_front_camera_rgb ...
[demo]    camera: average rate: 2x.xxx
[demo] 3/4 starting our model (YOLO-pose + shirt color) ...
[demo]    node ready
[demo] 4/4 running. The camera turns from person to person; ...
[demo]    said: "Hi Genie, my name is Anna"
ROBOT: Hello Anna, nice to meet you! You have a nice red shirt.
[demo]    camera looking at person 1 (blue) at 2.0 m
[demo]    said: "Hi Genie, my name is Max"
ROBOT: Hello Max, nice to meet you! You have a nice blue shirt.
...
```

Stop it with **Ctrl+C** or by closing the Isaac Sim window. The results are in `outputs/demo_<time>/`:

- `answers.txt`: every robot sentence;
- `node/`: annotated frames;
- `sim.log`, `node.log`.

Options:

| Option | Effect |
|---|---|
| `--dwell 15` | stay 15 s on each person |
| `--spin` | turn continuously instead of stopping at each person |
| `--minutes 5` | stop automatically after 5 minutes |
| `--headless` | no Isaac Sim window, e.g. over SSH |
| `--no-viewer` | do not open `rqt_image_view` |

If the robot model looks wrong while turning, the camera still works. To turn only the camera, run
the scene script by hand with `--no-rotate-robot`.

## Part 5C: ONE CLICK on the lab PC desktop (HOST)

After this one-time setup, a **double-click** on a desktop icon does the following:

- starts the Genie Sim container with a window;
- updates our code (`git pull`);
- runs the one-command demo from Part 5B.

**Set up the icons once.** In a normal terminal on the lab PC (prompt `sf@...`, **not** inside the
container):

```bash
cd ~/geniesim_workspace/genie_sim/Agibot-G2 && git pull     # the copy from Part 2B
bash g2-shirt-color/sim/install_desktop_shortcut.sh
```

This creates two icons on the desktop and in the app menu:

| Icon | What it does |
|---|---|
| **G2 Shirt Color Demo** | opens a terminal window and runs `sim/lab_start.sh` |
| **G2 Shirt Color Stop** | stops the container (`geniesim docker5.1 down`) |

If a double-click does nothing, right-click the icon and choose **Allow Launching** (Ubuntu asks this
once for every new icon).

`lab_start.sh` checks before it starts anything:

- that it runs on the host, not inside the container;
- that Docker works;
- that the `geniesim` command can be found;
- where your Genie Sim folder is (it finds it automatically).

It then allows windows from the container (`xhost +local:`) and starts the container with a window. If
the container is already running **without** a window, it restarts it. Finally it runs
`sim/demo_around.sh` inside the container.

Ctrl+C in the terminal stops the demo. The container keeps running; use the **Stop** icon to stop it.

The same works without icons, in a host terminal:

```bash
bash ~/geniesim_workspace/genie_sim/Agibot-G2/g2-shirt-color/sim/lab_start.sh
bash ~/geniesim_workspace/genie_sim/Agibot-G2/g2-shirt-color/sim/lab_start.sh --dwell 15 --minutes 5
GENIE_DIR=/other/path/genie_sim bash .../sim/lab_start.sh       # if the Genie Sim folder is found wrongly
```

## Part 6: Stop everything (HOST)

```bash
cd "$(cat ~/Agibot-G2/g2-shirt-color/sim/.genie_path)" && geniesim docker5.1 down
```

## Part 7: What to bring back (for the report and the slides)

From `$G2SC/outputs/`:

- `sim_frames/scene_inventory.json` and 2–3 `sim_frames/sim_*.png`
- `sim_analyzed/results.csv` and 2–3 `sim_analyzed/*_annotated.jpg`
- `sim_run/sim.log`, `sim_run/node.log` and 1–2 `sim_run/*_trigger.jpg` (if Part 5 worked)

Also note:

- the Genie Sim `VERSION`;
- the `--char-forward` value you needed, if any;
- what went wrong, if anything: which part, and the last 20 lines of the output.

## Troubleshooting (more in `docs/ISAAC_SIM.md`)

| Symptom | Cause / fix |
|---|---|
| `'geniesim docker5.1' cannot be used inside the container` | You are already inside the container (prompt `isaac-sim@...`). Either type `exit` to get back to the host, or do Part 2B, which works entirely inside the container |
| `bash: syntax error near unexpected token '&&'` | A placeholder like `<GENIE>` was typed literally. Use the commands as written now; they need no placeholder after Part 2 |
| `cd: /workspace/g2sc: No such file or directory` (prompt `isaac-sim@...`) | Part 2 was not done (or before `git pull`). Type `exit`, then on the HOST: `cd ~/Agibot-G2 && git pull` and repeat Part 2 |
| `can't open file ... [Errno 2] No such file or directory` in Part 3 | Our code is not in the folder the container mounts at `/workspace`. In the first tutorial version it was copied to `~/genie_sim`, which is not necessarily your Genie Sim folder. Run Part 2 again: `copy_to_container.sh` finds the right folder itself |
| Nothing happens for minutes after starting `omni_python` | first-start shader compilation. Wait up to 15 min. `nvidia-smi` shows GPU load |
| `Permission denied` writing `/workspace/.kit` | use `--kit-dir /tmp/kit/.kit` |
| PNGs black after `--warmup 200` | renderer issue. Try `--background ""` (default) and `--no-robot`. Send me `sim.log` |
| `geniesim docker5.1 into` opens a shell but `omni_python` is not found | your image or CLI version differs. `ls /isaac-sim` should exist. Run `/isaac-sim/python.sh sim/spawn_people_publish.py ...` instead |
| The robot looks wrong / is in the way | it is only decoration: `--no-robot` removes it, `--camera virtual` (the default) does not depend on it |
