# Isaac Sim camera tutorial: virtual, mounted and robot camera

For the lab session on the lab PC (Genie Sim container `geniesim3`, Isaac Sim 5.1, ROS 2 Jazzy).
Main lab tutorial: [ISAAC_SIM_LLAMA_LAB_TUTORIAL.md](ISAAC_SIM_LLAMA_LAB_TUTORIAL.md).

**Test status:** the camera code (`sim/spawn_people_publish.py`, `sim/camctl.py`) was tested only without a renderer
(controller logic, UDP, scene geometry). **No camera type has been rendered in Isaac Sim with this code yet.** The real
position of the mounted / robot camera on the G2 model has **not** been inspected. Section 1 shows how to check it.

Where commands run:

| Label | Where | Working directory | Environment |
|---|---|---|---|
| **HOST** | normal terminal on the lab PC | `~/Agibot-G2` (the repository) | none needed |
| **CONTAINER** | `geniesim docker5.1 into` (prompt `isaac-sim@...`) | `$G2SC` = `/workspace/g2sc` (or `/workspace/<path>/g2-shirt-color` if the repo lives inside the Genie Sim folder) | `source /opt/ros/jazzy/setup.bash` for `ros2` commands |

`sim/demo_full.sh` works from both: on the HOST it starts the container and runs itself inside it. In the
CONTAINER, first `cd /workspace/g2sc` (check with `ls sim/demo_full.sh`).

---

## 1. The three camera types

All three publish the same ROS 2 topic `/genie_sim/head_front_camera_rgb` at 640 × 400, so YOLO does not care which one
is used. Only one camera feeds YOLO per run: the one given with `--camera`.

### Virtual camera (`--camera virtual`, the default)

- **Where:** a camera prim `/World/G2HeadCam`, 1.45 m high (`--cam-height`), 0.3 m from the robot axis (`--cam-x`),
  pitched 12° down (`--cam-pitch` or the scene file). It sits on a circle around the robot axis and looks outwards.
- **Attached to the robot?** No. It is a separate prim in the world with the real G2 head-camera intrinsics
  (fx ≈ 304 px). It is not a model of the real head joints.
- **Rotation:** turning changes its yaw on that circle; tilt changes its pitch. Both are virtual.
- **Robot model:** the robot model turns with it (so the robot "faces" where the camera looks), unless
  `--no-rotate-robot` is passed to the sim script.
- **Use it when:** you want the most reliable demo. It is the camera all earlier lab runs used.

### Mounted camera (`--camera mounted`)

- **How:** a new camera prim is created as a child of a robot link: `<mount link>/g2sc_mounted_cam`. Default link
  `/genie/head_link3`, offset `0.1,0,0` m (`--mount-offset X,Y,Z`, in the robot's frame at start: X forward, Y left,
  Z up). At start it looks straight ahead (yaw 0) with the configured pitch.
- **When it moves:** it is attached to the link, so it moves with the robot model. Turning left/right turns the
  **whole robot model** (camera follows). Tilt up/down changes only the camera's own pitch (virtual tilt; the real G2
  head joint is not simulated).
- **Finding the right link:** start the sim once (any camera) and read the lines

  ```text
  [g2sc-sim] robot camera prim /genie/... at (x, y, z) looking (fx, fy, fz)
  [g2sc-sim] robot link /genie/...head... at (x, y, z)
  ```

  in `sim.log`, or all links in `sim/scene_inventory.json` → `robot_inspection.links` (path + world position).
  Pick the link at the height you want: head ≈ 1.4–1.6 m, chest ≈ 1.1–1.3 m (heights are typical, check the
  printed z values). Then `--mount-link <path> --mount-offset 0.12,0,0.05`.
- **Limitations:** (1) the default link is a guess from the head-camera path, not verified; (2) if the link prim is
  inside an instanced asset ("instance proxy"), a child camera cannot be created → the sim prints
  `mounted camera failed ... using the virtual camera`; (3) turning needs the robot model to be turnable (its physics
  payload is unloaded for that, like in the sweep demo); (4) the camera's position does not follow later joint motion
  (nothing moves the joints in this demo).

### Robot camera (`--camera robot`)

- **What:** the camera prim that is already inside the AGIBOT G2 USD. Default path
  `/genie/head_link3/head_front_Camera` (from the Genie Sim sources). Override with `--camera-path <prim>`.
- **Finding its real path:** the sim lists every camera under `/genie` in `sim.log`
  (`robot camera prim ... looking ...`) and in `scene_inventory.json` → `robot_inspection.cameras` (path, position,
  optical axis = "forward", focal length). If the requested path does not exist, the sim prints
  `camera prim ... not found; cameras under /genie: [...]` and takes the first camera with "head" in its path; if there
  is none, it falls back to the virtual camera and prints `falling back to the virtual G2 head camera`.
- **Movement:** it cannot rotate on its own. Turning left/right turns the whole robot model (the camera follows).
  **Tilt is not available** (the camera state reports `"tilt_supported": false`).
- **Orientation check:** `forward` in the log line is its viewing direction in the world (+x = towards the basic
  scene's red person). A camera pointing at the floor or sky shows that immediately in the image.
- **Intrinsics:** whatever the USD defines (not forced to 640 × 400 / fx 304); the render product is 640 × 400.

---

## 2. Launch commands

Full demo (Isaac Sim + YOLO + Llama + dashboard). HOST, in `~/Agibot-G2/g2-shirt-color`, or CONTAINER, in `$G2SC`:

```bash
bash sim/demo_full.sh --scene basic --camera virtual
bash sim/demo_full.sh --scene basic --camera mounted
bash sim/demo_full.sh --scene basic --camera mounted --mount-link /genie/head_link3 --mount-offset 0.12,0,0.05
bash sim/demo_full.sh --scene basic --camera robot
bash sim/demo_full.sh --scene basic --camera robot --camera-path /genie/head_link3/head_front_Camera
```

Add `--no-llm` for YOLO only, `--camera-mode manual|sweep|spin|static` to choose how it moves at start.

Only the Isaac Sim scene (no YOLO, no Llama, no dashboard; camera control works):

```bash
bash sim/demo_full.sh --scene basic --camera virtual --sim-only
bash sim/demo_full.sh --scene basic --camera mounted --sim-only
bash sim/demo_full.sh --scene basic --camera robot --sim-only
```

Same thing directly with Isaac Sim's Python (CONTAINER, in `$G2SC`):

```bash
bash sim/omni_run.sh sim/spawn_people_publish.py --scene basic --camera virtual --kit-dir /workspace/.kit --out outputs/sim_cam_virtual
bash sim/omni_run.sh sim/spawn_people_publish.py --scene basic --camera mounted --mount-link /genie/head_link3 --kit-dir /workspace/.kit --out outputs/sim_cam_mounted
bash sim/omni_run.sh sim/spawn_people_publish.py --scene basic --camera robot --kit-dir /workspace/.kit --out outputs/sim_cam_robot
```

Add `--headless` without a display, `--no-ros --save-every 30 --frames 600` to only save PNGs.

## 3. Switching camera type

**Live switching between virtual / mounted / robot is not supported** (the ROS 2 render product is created once at
start). Restart with another `--camera`:

1. Ctrl+C in the demo terminal (stops only the processes the script started; results are kept).
2. Run the same command with the other `--camera` value (Section 2). A second start takes about 1 minute.

What *can* change live: the camera's yaw / pitch and its motion mode (Section 4).

## 4. Manual camera control

The simulation listens for commands on UDP `127.0.0.1:47110` while it runs.

| Action | `camera_teleop.py` key (CONTAINER, `$G2SC`: `python3 camera_teleop.py`) | One-shot command | Dashboard (http://127.0.0.1:8080) | ROS 2 (`/g2sc/camera/cmd`) |
|---|---|---|---|---|
| Rotate left | `A` or ← | `python3 camera_teleop.py left 10` | ◀ left | `"{data: 'left 10'}"` |
| Rotate right | `D` or → | `python3 camera_teleop.py right 10` | right ▶ | `"{data: 'right 10'}"` |
| Tilt up | `W` or ↑ | `python3 camera_teleop.py up 5` | ▲ up | `"{data: 'up 5'}"` |
| Tilt down | `S` or ↓ | `python3 camera_teleop.py down 5` | ▼ down | `"{data: 'down 5'}"` |
| Reset | `R` | `python3 camera_teleop.py reset` | reset | `"{data: 'reset'}"` |
| Pause / resume sweep or spin | Space | `pause` / `resume` / `toggle` | pause/resume | `"{data: 'pause'}"` |
| Manual mode | `M` | `mode manual` | manual | `"{data: 'mode manual'}"` |
| Automatic sweep | `G` | `mode sweep` | sweep | `"{data: 'mode sweep'}"` |
| Continuous 360° spin | `O` | `mode spin` | 360° spin | `"{data: 'mode spin'}"` |
| Static | `T` | `mode static` | static | `"{data: 'mode static'}"` |
| Look at person N | `0`–`9` | `look 2` | look at: 0 1 2 … | `"{data: 'look 2'}"` |
| Continuous turning | – | `rotate 20` / `stop` | rotate / stop | `"{data: 'rotate 20'}"` |
| Speed / step | `+` / `-` | `speed 45`, `step 10` | sliders | `"{data: 'speed 45'}"` |
| Read state | – | `python3 camera_teleop.py state` | header line | `ros2 topic echo /g2sc/camera/state` |

Full ROS 2 command form (CONTAINER, after `source /opt/ros/jazzy/setup.bash`):
`ros2 topic pub --once /g2sc/camera/cmd std_msgs/msg/String "{data: 'left 30'}"`. The ROS 2 bridge
(`sim/camera_bridge.py`) is started by `demo_full.sh` (also with `--sim-only`).

Person numbers are the scene order (basic: 0 = red, 1 = blue, 2 = green). Any left/right/look command switches to
manual mode. Pitch is limited to −30° (up) … +45° (down).

Isaac Sim window keys: only when the sim script is started by hand with `--sim-keys` (arrows, Home = reset,
End = pause/resume). Not tested; not available through `demo_full.sh`. Prefer `camera_teleop.py`.

What works with which camera:

| Control | virtual | mounted | robot |
|---|---|---|---|
| left / right / look / sweep / spin | camera turns (robot model turns too) | whole robot model turns, camera follows | whole robot model turns, camera follows |
| up / down (tilt) | yes | yes (camera only) | **no** (`tilt_supported: false`) |
| reset | yes | yes | yaw only |

With `--no-rotate-robot` (sim script only), mounted and robot cameras cannot turn at all.

## 5. Camera view inside the Isaac Sim GUI

The Isaac Sim window (not headless) shows the third-person view. Menu names below come from the Omniverse Kit
viewport documentation (camera menu with **Cameras** and **Perspective** entries, Stage panel); the Isaac Sim 5.1
viewport page itself was not available online, so check the exact labels on screen.

1. The scene is open as soon as `[full] OK S1-S3 Isaac Sim scene running` appears.
2. In the **Stage** panel (right side), expand `World` and `genie`. Camera prims have a camera icon:
   - virtual: `/World/G2HeadCam`
   - mounted: `<mount link>/g2sc_mounted_cam`, e.g. `/genie/head_link3/g2sc_mounted_cam`
   - robot: e.g. `/genie/head_link3/head_front_Camera`
   Selecting a prim and pressing **F** frames it in the viewport.
3. To look through it: in the viewport's top-left toolbar open the camera menu (it usually reads **Perspective**)
   → **Cameras** → pick the camera prim.
4. The viewport now shows that camera.
5. Second viewport: Kit apps normally offer **Window → Viewport → Viewport 2** (not confirmed in the 5.1 docs). Set
   its camera menu to the robot camera and keep the first one on **Perspective**.
6. If no second viewport is available: keep the GUI on **Perspective** and watch the robot camera in the dashboard or
   `rqt_image_view` (Section 6) — that is the image YOLO really gets.
7. Back to normal: camera menu → **Perspective**.

Three different things — do not mix them up:

| What you change | Effect on YOLO |
|---|---|
| The viewport's camera (step 3) | **none**: only what you see in the GUI |
| `--camera virtual / mounted / robot` at start | **yes**: the ROS 2 render product uses that prim |
| Yaw / pitch / mode (Section 4) | **yes**: the same camera prim moves, YOLO sees the new view |

Moving the GUI view with the mouse in **Perspective** never moves the robot camera.

## 6. YOLO camera visualization

| What | Where |
|---|---|
| Raw robot camera | `ros2 run rqt_image_view rqt_image_view /genie_sim/head_front_camera_rgb` |
| YOLO-annotated image (boxes, `#track` ids, torso polygon, color + share, `d` = detection confidence, `c` = color confidence, TARGET, FPS / latency line) | dashboard http://127.0.0.1:8080 or `rqt_image_view /shirt_color/annotated` |
| People list, colors, confidences, arm pose | dashboard table, or `ros2 topic echo --once /shirt_color/result` |

Topics:

```text
/genie_sim/head_front_camera_rgb   sensor_msgs/Image rgb8 640x400   Isaac Sim -> YOLO
/shirt_color/annotated             sensor_msgs/Image bgr8           YOLO overlay
/shirt_color/result                std_msgs/String JSON              results (+ "perception" schema 1.0)
/g2sc/camera/state                 std_msgs/String JSON              camera kind, yaw, pitch, mode, world pose
```

Checks (CONTAINER, `source /opt/ros/jazzy/setup.bash`):

```bash
ros2 topic hz /genie_sim/head_front_camera_rgb                       # expect "average rate: 10-30"
ros2 topic echo --once --no-arr /genie_sim/head_front_camera_rgb    # height: 400, width: 640, encoding: rgb8
grep "first frame" outputs/full_demo_*/yolo.log | tail -1            # what YOLO received (size, encoding, brightness)
python3 camera_teleop.py state | grep -E 'camera_kind|"prim"'         # which camera prim feeds the render product
```

Is YOLO seeing the intended camera? Turn it (`python3 camera_teleop.py left 30`): the annotated image must turn too.
`/g2sc/camera/state` → `camera_world.prim` names the prim used for the render product.

## 7. Troubleshooting

| Problem | Check / fix |
|---|---|
| Camera not found | `grep -E "camera prim|cameras under|falling back" outputs/*/sim.log`; use a listed path with `--camera-path` |
| Camera points the wrong way | `grep "robot camera prim" sim.log` (forward vector); virtual: `python3 camera_teleop.py reset`, `look 0` |
| Robot body blocks the view | virtual: start the sim script with `--cam-x 0.5`; mounted: larger X offset `--mount-offset 0.2,0,0` |
| Black camera image | `grep "first frame" yolo.log` (mean brightness); keep `--kit-dir /workspace/.kit`; wait for the shader cache; try `--lighting bright` |
| Wrong camera height | virtual: `--cam-height 1.45` (sim script); mounted: other link or Z offset; check `camera_world.position_m` in the state |
| Wrong mounting link | `python3 -c "import json;[print(l) for l in json.load(open('outputs/full_demo_X/sim/scene_inventory.json'))['robot_inspection']['links']]"` and pick another |
| Instance proxy (mounted camera cannot be created) | `grep "mounted camera failed" sim.log` → use `--camera robot` or `virtual` |
| Camera movement does nothing | `python3 camera_teleop.py state` (no answer = sim not running or another sim holds UDP 47110); robot camera: tilt is not supported |
| ROS 2 image topic missing | `ros2 topic list`; `ros2 daemon stop; ros2 daemon start`; same `RMW_IMPLEMENTATION` / `ROS_DOMAIN_ID` in all shells; `grep "ROS 2" sim.log` |
| YOLO image not updating | `ros2 topic hz /shirt_color/annotated`; `tail -50 yolo.log` (full tracebacks); the script restarts YOLO up to 3 times |
| Dashboard camera buttons do nothing | header dot "sim control" red → sim not answering on UDP; `tail dashboard.log`; use `camera_teleop.py` |
| Viewport differs from the YOLO image | expected if the viewport is on **Perspective** or another camera (Section 5); YOLO always uses the `--camera` prim |

## 8. Quick reference

```bash
bash sim/demo_full.sh --scene basic --camera virtual          # launch, virtual camera
bash sim/demo_full.sh --scene basic --camera mounted          # launch, mounted camera
bash sim/demo_full.sh --scene basic --camera robot            # launch, original robot camera
python3 camera_teleop.py mode manual                           # manual control (then: python3 camera_teleop.py)
python3 camera_teleop.py mode sweep                            # automatic sweep between people
python3 camera_teleop.py mode spin                             # continuous 360 deg rotation
python3 camera_teleop.py reset                                 # reset yaw / pitch
xdg-open http://127.0.0.1:8080                                 # live YOLO view (HOST browser), or:
ros2 run rqt_image_view rqt_image_view /shirt_color/annotated
# stop: Ctrl+C in the demo terminal
```
