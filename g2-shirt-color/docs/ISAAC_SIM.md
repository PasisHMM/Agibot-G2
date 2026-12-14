# Isaac Sim: G2 head camera + people with colored shirts

> Newer guides: [ISAAC_SIM_LLAMA_LAB_TUTORIAL.md](ISAAC_SIM_LLAMA_LAB_TUTORIAL.md) (full demo, one command) and
> [ISAAC_SIM_CAMERA_TUTORIAL.md](ISAAC_SIM_CAMERA_TUTORIAL.md) (virtual / mounted / robot camera, controls, GUI viewport).

Target: the lab computer (Linux, RTX 6000) with the Genie Sim Docker image `geniesim3`
(Isaac Sim 5.1 + Isaac Sim 6.2 + ROS 2 Jazzy), started through the `geniesim` CLI.

## What works and what is not yet verified

| Part | Status |
|---|---|
| Building the scene: ground, wall, lights, G2 robot USD, virtual G2 head camera, 3 Isaac Sim characters loaded from the NVIDIA asset server | **Tested** on the laptop in `geniesim4` (Isaac Sim 6.2, Kit 110.4) |
| Shirt recoloring | **Tested** (6.2): exactly the upper-body garments were recolored, see the table below |
| Rendering, PNG saving, ROS 2 camera topic, our node on the sim topic | **Not tested**: Docker on WSL2 has no Vulkan, so Isaac Sim cannot render on the laptop. First run on the lab computer |
| Isaac Sim 5.1 (`omni_python` in `geniesim3`) | Not tested. Uses only standard USD / Replicator / ros2-bridge APIs; character folder names have 5.1 and 6.2 variants built in |

Recoloring result on 6.2 (`outputs/sim_test/scene_inventory.json`):

| Person | Asset | Recolored (upper body) | Left alone |
|---|---|---|---|
| 0, red, 1 m from camera | male_adult_construction_03 | shirt, safety vest, reflective vest strips | jeans, boots, hard hat, ear protection, skin |
| 1, blue, 2 m from camera | female_adult_police_02 | police shirt, safety vest, reflective strips | pants, shoes, hat, gloves, radio, skin |
| 2, green, 3 m from camera | male_adult_medical_01 | lab coat, scrubs shirt | scrubs pants, sneakers, stethoscope, badge, skin |

## Why this approach

The simplest path that changes no AgiBot code is **our own standalone Isaac Sim script**:
`sim/spawn_people_publish.py`. It builds its own small stage:

- the G2 robot USD from the Genie Sim assets, gravity 0 so it does not sag;
- the G2 head camera (640x400, fx≈304 as on the real robot);
- three human characters;
- the camera published as a ROS 2 topic with the same name as Genie Sim uses, `/genie_sim/head_front_camera_rgb`.

Options that were checked and not used:

- **Genie Sim benchmark** (`geniesim benchmark run g2op_... --app.enable_ros=true`). It publishes the head camera, but it has no hook to add people. `--benchmark.preview=true` saves one PNG per layout and exits. All g2op scenes are tabletop scenes, so people would stand behind a table.
- **Light ROS 2 scene** (`scene_pnp_g2_op`, `launcher_ovrtx_isaac_physx`). Its YAML defines `/genie_sim/head_front_camera_rgb`, but it renders with OVRtx and the `characters:` field has no consumer in the repo. Whether skinned people render there is unknown.

Facts used (Genie Sim 3.5.0/3.6.0 sources and Isaac Sim 5.1 docs):

| Item | Value |
|---|---|
| Robot USD | `/geniesim_assets/robot/G2_omnipicker/robot_fix.usda` |
| Head camera prim | `/genie/head_link3/head_front_Camera` (640x400) |
| Container | mounts the repo at `/workspace` and the assets at `/geniesim_assets`; uses `--network host`; ROS 2 with Cyclone DDS on loopback |
| `omni_python` | Isaac Sim's own Python (5.1 in `geniesim3`) |
| `python3` | Python 3.12 with ROS Jazzy |
| Kit token directories | must point to a writable folder (`/workspace/.kit`), otherwise camera buffers are empty in `geniesim3`. Same workaround as Genie Sim's `app_launcher.py` |
| Character assets | load from NVIDIA's asset server (S3), so the **lab computer needs internet** for them |

## Steps on the lab computer

Prerequisites: Genie Sim is installed as your team uses it (`geniesim` CLI, `geniesim3` image), and
this repository is cloned, e.g. to `~/Agibot-G2`.

**1. Host:** start the Genie Sim container without the GUI.

```bash
cd ~/genie_sim                       # your Genie Sim checkout
cat VERSION                          # write it into the report (3.5.0 or 3.6.0)
geniesim docker5.1 up --headless
docker ps --format '{{.Names}}'      # expect: geniesim3
```

**2. Host:** run the whole demo with one command.

```bash
cd ~/Agibot-G2/g2-shirt-color
bash sim/run_sim.sh ~/genie_sim geniesim3 90
```

`run_sim.sh` does the following:

1. It copies this folder to `~/genie_sim/g2sc`. That is a new folder; nothing of AgiBot's is changed.
2. It runs `sim/in_container.sh` inside the container, as your user. The in-container script then:
   - **First run only:** creates `g2sc/.venv-sim`, a venv over the container's ROS 2 Python, and installs ultralytics 8.4.145, lap, PyYAML and NumPy. It also installs torch if missing (needs internet), and downloads the models if they are missing.
   - Starts `omni_python sim/spawn_people_publish.py --headless --save-every 60`. The first start can take **several minutes** while the shader cache is built.
   - Waits for `/genie_sim/head_front_camera_rgb` and prints its rate.
   - Starts `ros2_node.py` on that topic (continuous mode, every 3rd frame, saving annotated frames).
   - Publishes `"Hi Genie, my name is Anna"` on `/shirt_color/utterance` and prints the robot sentence.
   - Keeps running for 90 s.

Expected output (if all goes well):

```
[g2sc-sim] robot /geniesim_assets/robot/G2_omnipicker/robot_fix.usda at /genie
[g2sc-sim] virtual G2 head camera at x=0.3 z=1.45 m, pitch 12.0 deg down, 640x400
[g2sc-sim] person 0: male_adult_construction_03.usd at (1.3, 0.25), height 1.94 m, recolored 3 of 8 meshes
[g2sc-sim] person 1: female_adult_police_02.usd at (2.3, -0.75), height 1.84 m, recolored 3 of 9 meshes
[g2sc-sim] person 2: male_adult_medical_01.usd at (3.3, 0.8), height 1.91 m, recolored 2 of 7 meshes
[g2sc-sim] ROS 2: publishing /genie_sim/head_front_camera_rgb (Rgb)
[g2sc-sim] running ...
average rate: 10-30   (depends on the GPU)
--- node
... ROBOT: Hello Anna, nice to meet you! You have a nice red shirt.
```

**3. Results** (on the host):

- `~/genie_sim/g2sc/outputs/sim_run/`: annotated frames (`*_trigger.jpg`, `*_frame.jpg`), JSON, `sim.log` and `node.log`.
- `~/genie_sim/g2sc/outputs/sim_frames/`: raw camera PNGs and `scene_inventory.json`.

Copy the interesting ones into `g2-shirt-color/docs/` or the slides.

## Manual mode, with two shells and a GUI

```bash
geniesim docker5.1 up                 # with GUI
geniesim docker5.1 into               # shell 1
cd /workspace/g2sc && omni_python sim/spawn_people_publish.py --save-every 60 --out outputs/sim_frames
geniesim docker5.1 into               # shell 2
cd /workspace/g2sc && source /opt/ros/jazzy/setup.bash
.venv-sim/bin/python ros2_node.py --ros-args -p image_topic:=/genie_sim/head_front_camera_rgb -p save_dir:=outputs/sim_run
ros2 topic pub --once /shirt_color/utterance std_msgs/msg/String "{data: 'my name is Anna'}"
ros2 run rqt_image_view rqt_image_view /shirt_color/annotated      # if rqt is installed in the image
```

## Options of `spawn_people_publish.py`

| Option | Default | Use |
|---|---|---|
| `--camera virtual\|robot` | `virtual` | `virtual` is a camera 0.3 m in front of the robot origin at G2 head height (`--cam-x 0.3`, `--cam-height 1.45`, `--cam-pitch 12`), so the robot head mesh does not block it, with the real intrinsics. `robot` uses the head camera prim inside the robot USD. Its pose depends on the robot's default joint state, which has not been checked |
| `--people characters\|billboard\|none` | `characters` | `billboard` is the fallback: real photos on upright panels, `--billboard a.jpg,b.png,c.jpg` (1 / 2 / 3 m from the camera) |
| `--people-json file.json` | 3 built-in people | `[["asset_rel_path", x, y, [r, g, b]], ...]` for your own colors and positions |
| `--char-forward=+x\|-x\|+y\|-y` | `-y` | the characters' facing axis; `-y` was checked on Isaac Sim 5.1 (people face the camera). If people show their **back**, try another value; write it with `=`, e.g. `--char-forward=-x` |
| `--recolor solid\|tint\|none` | `solid` | `solid` binds a plain colored material to the shirt meshes; `tint` changes `diffuse_tint` of the original material |
| `--shirt-regex` / `--exclude-regex` | see `--help` | which meshes count as upper-body clothing (checked against the mesh and material names) |
| `--background usd` | none | e.g. a Genie Sim background USD instead of ground and wall |
| `--depth` | off | also publish `/genie_sim/head_front_camera_depth` |
| `--no-ros --save-every N` | | PNGs only, with no ROS needed. Then analyze them with `run_images.py outputs/sim_frames` |
| `--list-characters` | | print all character USDs on the asset server (22 on 6.2) |
| `--assets-root URL/path` | Isaac setting / S3 | local Isaac asset pack for offline use |

## Troubleshooting

| Problem | Fix |
|---|---|
| `ERROR_INCOMPATIBLE_DRIVER` / `vkCreateInstance failed` and `done: 0 frames` | Isaac Sim cannot use the GPU for rendering (this happens on WSL2 Docker). On the lab computer, start the container with the `geniesim` CLI. A manual `docker run` needs `--gpus all -e NVIDIA_DRIVER_CAPABILITIES=all`. |
| `person i: could not load any of ...` | No internet access to the NVIDIA asset server, or the folder names differ. Run `--list-characters` and pass paths with `--people-json`. |
| PNGs are black, or `empty annotator buffer` | Kit token problem: keep `--kit-dir /workspace/.kit` (set by `in_container.sh`). Increase `--warmup`. |
| `ROS 2 publishing FAILED` | Use `--no-ros --save-every 30` and `run_images.py outputs/sim_frames`. That is the same analysis, just offline. |
| Topic exists but the node gets nothing | Both sides must use the same RMW. Inside the container the profile sets Cyclone DDS on loopback, so start everything from `geniesim docker5.1 into` or `run_sim.sh`. If needed, `export RMW_IMPLEMENTATION=rmw_fastrtps_cpp` in **both** shells. |
| People seen from behind / sideways | Use `--char-forward=-x` (or `=+x`, `=+y`). The default `-y` was correct on Isaac Sim 5.1. |
| People in T-pose | `--pose arms_down` (default since 2026-12-14) lowers the arms with a static UsdSkel pose (`sim/armpose.py`); check with `sim/pose_check.py`. `--pose original` keeps the T-pose. See ISAAC_SIM_LLAMA_LAB_TUTORIAL.md, S2 |
| Robot stands in the camera view / robot head camera points elsewhere | Use `--camera virtual` (default), or `--no-robot`. |
| `geniesim benchmark run` now uses Isaac 6.2 (Genie Sim 3.6.0) | Not relevant here: our script always runs under `omni_python`. In `geniesim3` that is 5.1; to use 6.2, run it with `python3` instead. |
