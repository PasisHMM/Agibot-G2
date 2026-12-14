# LAB_PC_SYSTEM_MAP (agent reference; scanned 2026-12-14; dense, not for humans)
# Scope: lab PC Precision-5860-Tower. Sim stack = GenieSim 3.5.0 + docker container geniesim3 (Isaac Sim 5.1). Read-only scan.
# Related: docs/reports/2026-12-14-lab-pc-full-session.md (history/state). Verify paths before use; they may drift.

## HOST
os=Ubuntu24.04.2 kernel=6.8.0-149 user=sf uid=1000 gid=1000 locale=de (tool output German: "Fertig","insgesamt","Keine Berechtigung")
gpu=RTX6000Ada 49140MiB driver=580.196.07 cuda=13.0 | ram=250G | cpu=Xeon w7-2575X 44thr governor=powersave | /=1.9T ~1.6T free
host_ros=Humble (/opt/ros/humble) -> INCOMPATIBLE with container Jazzy. Never run ros2 cmds on host for sim topics.
host_tools: docker, ollama, python3; MISSING: gh, bc, python3-yaml, git identity, github credentials (no push possible)
docker_images: registry.agibot.com/genie-sim/geniesim3:latest id=d9d1d232cb96 52.4GB | osrf/ros:humble-desktop | ubuntu:22.04
docker_volumes: geniesim3-isaacsim-kit-cache, geniesim3-ovrtx-cache
geniesim_cli=~/.local/bin/geniesim -> ~/.local/share/uv/tools/geniesim-cli/bin/geniesim (uv tool; src source/geniesim_cli/src/geniesim_cli/{cli.py,commands/docker.py})
ollama: 0.40.22 /usr/local/bin/ollama systemd=ollama(enabled,user ollama) api=http://127.0.0.1:11434 models=/usr/share/ollama/.ollama/models(not readable by sf) model=llama3.3:70b(42GB,~41.7GB VRAM loaded,num_ctx3072 => 100%GPU) keep_alive=30m first_load~76s

## REPOS
~/Agibot-G2                         MAIN repo (git, branch main, remote github PasisHMM/Agibot-G2). Edit HERE.
  g2-shirt-color/                   YOLO shirt color + Isaac Sim people scene + Llama bridge
  g2-gestures/                      OmniHand Pro / G2 arm gesture app
  docs/                             session reports, this map
~/geniesim_workspace/genie_sim      GenieSim upstream checkout (git AgibotTech/genie_sim, HEAD 795b3fc7, VERSION 3.5.0). == /workspace in container
~/geniesim_workspace/genie_sim/Agibot-G2   STALE second clone (branch feature/isaac-sim-llama-integration @6833ba7, untracked .venv-sim). NOT used by launchers. Do not edit.

## GENIESIM CHECKOUT LAYOUT (host ~/geniesim_workspace/genie_sim == container /workspace)
AGENTS.md README.md VERSION(3.5.0)
source/{geniesim,geniesim_cli,geniesim_ros(COLCON_IGNORE),geniesim_benchmark,geniesim_teleop,geniesim_world,geniesim_dream,geniesim_scene_agent,data_collection,agent2act,rlinf_geniesim,scene_reconstruction,external}  (each has AGENTS.md)
docker/{Dockerfile(.5.1,.4.5,.post-train*),entrypoint.sh(bind-mounted as /usr/local/bin/geniesim-entrypoint),into.sh,start.sh,mirrors.toml,...}
devel/ devel_build/ devel_log/      colcon outputs (ros build)
3rdparty/                           ik_solver whl cp311/cp312, pyuipc whl sm89/sm120
.kit/ (922M)                        kit dir passed as --kit-dir /workspace/.kit (cache,data,documents,logs). Shader cache lives here.
Documents/Kit/shared/screenshots    root-owned, unreadable by sf
debug_preview/ output/              upstream leftovers
scripts/{g2_gestures.py,fake_infer_server.py,omnihand_pro/1769940285147145/...}   user leftovers
my_scripts/omnihand_pro/o12_hand_description-o12_t3/assets/{urdf/,urdf_mesh_col/,meshes/(20 STL + collision/)}  OmniHand Pro URDF source (user-provided)
g2sc/        COPY of ~/Agibot-G2/g2-shirt-color (made by g2-shirt-color/sim/copy_to_container.sh). + .venv-sim(277M) outputs(1.2G) models/{yolov8n-pose.pt,yolov8s-pose.pt}
g2gestures/  COPY of ~/Agibot-G2/g2-gestures (made by demo_gestures.sh; manual: rsync -a --exclude outputs --exclude gestures/custom ~/Agibot-G2/g2-gestures/ ~/geniesim_workspace/genie_sim/g2gestures/) + outputs/
RULE: container runs the COPY. After editing ~/Agibot-G2, re-copy before testing in container.

## CONTAINER geniesim3
create: cd ~/geniesim_workspace/genie_sim && geniesim docker5.1 up [--headless]   (GENIESIM_WORKSPACE default = CWD -> must cd first; lab_start.sh does)
remove: geniesim docker5.1 down ; shell: geniesim docker5.1 into ; refuses `up` if exited container exists -> down first (lab_start.sh handles)
env overrides: GENIESIM_IMAGE GENIESIM_CONTAINER GENIESIM_WORKSPACE GENIESIM_CACHE_ROOT(default ~/docker/isaac-sim)
config: network=host ipc=private privileged=true shm=64MB gpus=all runtime=runc entrypoint=/usr/local/bin/geniesim-entrypoint cmd="tail -f /dev/null" workdir=/workspace user=root(entrypoint remaps isaac-sim 1234->HOST_UID 1000)
mounts (host -> container):
  ~/geniesim_workspace/genie_sim            -> /workspace                                  rw
  ~/GenieSimAssets (41G)                    -> /geniesim_assets                            rw
  ~/docker/isaac-sim/cache/main (3.4G)      -> /home/isaac-sim/.cache
  ~/docker/isaac-sim/cache/computecache     -> /home/isaac-sim/.nv/ComputeCache
  ~/docker/isaac-sim/logs                   -> /home/isaac-sim/.nvidia-omniverse/logs
  ~/docker/isaac-sim/config                 -> /home/isaac-sim/.nvidia-omniverse/config
  ~/docker/isaac-sim/data                   -> /home/isaac-sim/.local/share/ov/data
  ~/docker/isaac-sim/pkg                    -> /home/isaac-sim/.local/share/ov/pkg
  vol geniesim3-isaacsim-kit-cache          -> /usr/local/lib/python3.12/dist-packages/isaacsim/kit/cache
  vol geniesim3-ovrtx-cache                 -> /usr/local/lib/python3.12/dist-packages/ovrtx/bin/cache
  /tmp/.X11-unix, ~/.Xauthority(ro)->/home/isaac-sim/.Xauthority, /dev/input, /usr/share/nvidia/nvoptix.bin(ro)
  ~/geniesim_workspace/genie_sim/docker/entrypoint.sh -> /usr/local/bin/geniesim-entrypoint (ro)
env: DISPLAY=:1 ROS_DISTRO=jazzy ACCEPT_EULA=Y OMNI_KIT_ACCEPT_EULA=Y PRIVACY_CONSENT=Y HOST_UID=1000 HOST_GID=1000 GENIESIM_PY_CMD=omni_python
     OMNI_SERVER=https://omniverse-content-production.s3-us-west-2.amazonaws.com/Assets/Isaac/5.1 PIP_BREAK_SYSTEM_PACKAGES=1 MIN_DRIVER_VERSION=570.169
/etc/profile.d/geniesim.sh (only with bash -l): GENIESIM_IN_CONTAINER=1 GENIESIM_ASSETS_PATH=/geniesim_assets SIM_REPO_ROOT=/workspace ENABLE_SIM=1
     RMW_IMPLEMENTATION=rmw_cyclonedds_cpp ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST CYCLONEDDS_URI=<lo only, peer 127.0.0.1> WARP_CACHE_PATH=/tmp/geniesim-newton-warp-$UID ; sources /opt/ros/jazzy/setup.bash
users: isaac-sim uid1000 home=/home/isaac-sim ; root. os=Ubuntu24.04.2

### Two Isaac Sims in the image (do not confuse)
A) /isaac-sim  = Isaac Sim 5.1.0-rc.19 (Kit, python 3.11.13 at /isaac-sim/kit/python/bin/python3). USED BY OUR PROJECTS.
   launch python: omni_python (/usr/local/bin/omni_python): strips /opt/ros from PYTHONPATH/LD_LIBRARY_PATH, adds /isaac-sim/exts/isaacsim.ros2.bridge/jazzy/{lib,rclpy}, sources /isaac-sim/setup_ros_env.sh, exec /isaac-sim/python.sh
   numpy fix REQUIRED: LD_LIBRARY_PATH += dir of libgfortran-040039e1.so* (found: /isaac-sim/kit/python/lib/python3.11/site-packages/numpy.libs/). Without it: "ImportError: Error importing numpy". Wrapper: g2-shirt-color/sim/omni_run.sh (does fix + exec omni_python). demo_gestures.sh does same inline.
   other: /isaac-sim/{isaac-sim.sh,runheadless.sh,runapp.sh,python.sh,setup_ros_env.sh,clear_caches.sh,apps/*.kit} ; exts isaacsim.ros2.{bridge,sim_control,tf_viewer,urdf}; bridge has humble+jazzy builds
B) pip isaacsim 6.2.0.0 in system python3.12 (/usr/local/lib/python3.12/dist-packages; launcher /usr/local/bin/isaacsim; also newton 1.6.1, mujoco-warp 3.12, warp-lang 1.19). Used by upstream GenieSim tooling, NOT by g2sc/g2gestures.
system python3.12 pkgs: torch 2.11.0 torchvision 0.26 numpy 2.3.1 opencv-python 5.0.0.93 opencv-python-headless-noffmpeg 4.14
project venv: /workspace/g2sc/.venv-sim (py3.12, system-site? created by g2sc/sim/setup_venv.sh; torch 2.11.0+cu130, ultralytics 8.4.145, pytest 7.4.4). Runs YOLO node, llm_bridge, dashboard, tests (also g2gestures tests).
ROS: /opt/ros/jazzy (system, for ros2 CLI + venv nodes). Isaac's internal rclpy for omni_python. Mixing both -> rcl_interfaces convert_from_py assertion.
debug: /opt/pyspy/bin/py-spy (installed by agent; run as root: docker exec -u 0 geniesim3 /opt/pyspy/bin/py-spy dump --locals --pid N)

### Exec patterns (agent has no TTY; host launchers use `docker exec -it` -> "the input device is not a TTY")
docker exec -u 1000 -e HOME=/home/isaac-sim -w /workspace/g2sc geniesim3 bash -lc '<cmd>'          # -l loads ROS/env profile
docker exec -u 1000 -e HOME=/home/isaac-sim -w /workspace/g2sc geniesim3 bash -lc 'bash sim/demo_full.sh --no-llm --check'
docker exec -u 1000 -e HOME=/home/isaac-sim -w /workspace/g2sc geniesim3 bash -lc '.venv-sim/bin/python -m pytest -q tests'            # 137 pass
docker exec -u 1000 -e HOME=/home/isaac-sim -w /workspace/g2gestures geniesim3 bash -lc '/workspace/g2sc/.venv-sim/bin/python -m pytest -q tests'  # 44 pass
isaac app: ... bash -lc 'bash /workspace/g2sc/sim/omni_run.sh <script.py> --headless --kit-dir /workspace/.kit ...'
long runs: run_in_background or `&` + until-grep loops on log; harness blocks foreground `sleep N` >~ few s chains.

## /geniesim_assets (41G, == ~/GenieSimAssets, own AGENTS.md, python pkg geniesim_assets)
robot/{G2_90d,G2_crsB_90d,G2_crsB_omnipicker,G2_crsB_wuji,G2_omnipicker,G2_place_workpiece,G1_120s,G1_omnipicker,aloha,arx}
  G2_*/ robot.usd robot.usda robot_fix(ed).usda robot_scoop.usda configuration/robot_{robot,base,physics,sensor}.usd
  used: /geniesim_assets/robot/G2_omnipicker/robot_fix.usda (g2-gestures robot mode, g2-shirt-color G2)
  referenced but ABSENT: /geniesim_assets/robot/G2_omnihand_pro/robot_fix.usda, /geniesim_assets/hands/OmniHand_Pro_2025/* (code has fallbacks)
scenes/{blank,GDK(demo.usda,Aligned.usd,...),scene_pnp_g2_op(robot.urdf,robot*.usda,scene.yaml,manifest.json)}
objects/{benchmark(character/benchmark_character_000..012),genie,iros,omni6DPose,open_world_*,store_*,hotel_*,sft,edited}
background/{classroom,home,home_00,kitchen,laboratory,market,hotle,common,...} interaction/benchmark_*  mujoco/ real2sim/*.zip tools/
People in g2sc do NOT come from here: Isaac S3 <root>/Isaac/People/Characters/<rel>.usd (needs internet), root = OMNI_SERVER 5.1 (S3_ROOTS in sim/spawn_people_publish.py; override --assets-root). Default chars in sim/scenes.py DEFAULT_ASSETS.

## PROJECT RUNTIME MAP
### g2-shirt-color (container path /workspace/g2sc)
host launchers: sim/lab_start.sh [--no-pull --container-only --headless] ; sim/demo_full.sh [--no-llm --scene basic|extended --camera head|virtual --camera-mode sweep|spin|manual|static --max-fps N --check] ; sim/lab_stop.sh ; sim/lab_terminal.sh
in-container: sim/in_container.sh sim/run_sim.sh sim/omni_run.sh sim/setup_venv.sh ; Isaac script sim/spawn_people_publish.py (+armpose.py camctl.py scenes.py camera_bridge.py)
nodes: ros2_node.py (YOLO; params stall_resubscribe_s float 5.0, stall_restart_after int 2 -> os.execv self-restart) ; llm_bridge.py ; dashboard.py ; camera_teleop.py
configs: configs/default.yaml configs/llm.yaml(model llama3.3:70b host 127.0.0.1:11434 timeout_s120 num_ctx3072 keep_alive30m greeting_template true) configs/scenes/
outputs: /workspace/g2sc/outputs/full_demo_<YYYYMMDD_HHMMSS>/{command.txt,environment.json,sim.log,yolo.log,llm.log,llm_check.log,dashboard.log,camera_bridge.log,viewer.log,deps_check.log,perception.jsonl,metrics.csv,conversations.jsonl,scene_config.json,scene_inventory.json,ground_truth.json,evaluation_*,confusion_matrix.csv,raw_frames/,annotated_frames/,sim/(camera_state.jsonl)}
log markers: "[g2sc-sim] running", "first frame:", "re-subscribing (#N)", "restarting the YOLO node", "camera moved in the viewport", answer tags GREETING|LLM|FALLBACK|ERROR
topics: /genie_sim/head_front_camera_rgb (~59-67Hz, sim ~120-137fps) /genie_sim/head_front_camera_depth /shirt_color/{result,annotated,sentence,trigger,utterance} /llm/{query,response,status}
ports: UDP 47110 camera control (camera_teleop.py; tests 47198/47199) | HTTP 8080 dashboard | 11434 ollama
USD prims: /World/Person<N>(/Char/Skel) /World/Poses/Person<N>_arms_down /World/Looks/{Shirt,Wall,Ground,Billboard} /World/{Ground,Wall,Billboard,Background,Sun,DomeLight,G2,G2HeadCam,Cam}

### g2-gestures (container path /workspace/g2gestures)
host launchers: demo_gestures.sh [--hand right|left --mode hand|robot --headless --gesture X --exit-after S --asset P --get-assets --check] ; demo_robot_omnihand.sh
app: gesture_app.py (Isaac script; args --mode --hand --asset --out --kit-dir --headless --gesture --exit-after --port) ; robot_omnihand_app.py ; inspect_joints.py
cli: gesture_cli.py <play X|screenshot|...> ; UDP 127.0.0.1:47120 default, override env G2G_PORT
core: gestures_core/{isaac_rig.py(import_urdf, add_default_lights, close_up_camera),assembly.py,assets.py,controller.py,library.py,model.py,multirig.py,net.py,urdf.py,usd_inspect.py,combo.py,jointtest.py}
hand URDF: package:// resolved into outputs/run_*/omnihand_pro_<hand>_resolved.urdf ; meshes -> /workspace/my_scripts/omnihand_pro/o12_hand_description-o12_t3/assets/meshes{,/collision}/*.STL (21 visual, 23 collision; all exist)
  search order: g2gestures/assets/agilink_omnihand_pro_description/urdf/omnihand_pro_<hand>.urdf (absent) -> search.json scan -> found my_scripts copy
outputs: /workspace/g2gestures/outputs/run_<ts>/{console.log,gestures.jsonl,search.json,*_resolved.urdf,shot_*.png}
USD prims: /omnihand_pro_<hand>/root_joint (articulation root, fixed to world) /World/G2G_CloseCam /World/G2G_Lights/{Dome,Sun} /World/OmniHand_{Left,Right} /World/Assembly /World/g2g_fix_to_world
open issue: viewport/screenshot shows no hand (black -> grey after lights). Untested fix: camera clippingRange (0.01,1000) in close_up_camera (uncommitted).

## LLAMA / OLLAMA (host side; container reaches it via host network)
service: systemd /etc/systemd/system/ollama.service ExecStart=/usr/local/bin/ollama serve User=ollama Restart=always WantedBy=default.target ; no drop-ins, no OLLAMA_* env (defaults: listen 127.0.0.1:11434, models /usr/share/ollama/.ollama/models)
installed via: curl -fsSL https://ollama.com/install.sh | sh (user did, sudo) ; version 0.40.22
models: llama3.3:70b id=a6eb4748fd29 42GB arch=llama params=70.6B quant=Q4_K_M ctx_max=131072 caps=completion,tools stop=<|eot_id|> etc. ONLY model installed.
  alternatives (not installed): llama3.1:8b 4.9G (<1s answers, weaker) ; llama3.2:3b 2G (old default; tests use it via fake server) ; llama4:scout 67G (spills to CPU) ; 405b/maverick unusable
cmds: ollama list | ollama ps (shows PROCESSOR 100% GPU / CPU split) | ollama stop llama3.3:70b (unload, files stay) | ollama pull <m> | curl -s 127.0.0.1:11434/api/tags | /api/chat | /api/ps
  logs: journalctl -u ollama -f (needs sudo? readable as sf usually)
perf (with Isaac Sim+YOLO running): load cold 76s ; warm ready 0.3s ; prompt eval ~670 tok: 1.0s cold / 0.10-0.13s cached prefix ; gen ~10.3 tok/s (bandwidth bound: 42GB/token, GPU shared, sim uses 62-71%) ; typical answer 44 tok = 4.4-5.3s ; num_ctx 4096 -> 3-4% CPU spill, 9.4 tok/s
project integration (g2-shirt-color):
  config configs/llm.yaml: backend ollama | openai_compat(llama.cpp server http://127.0.0.1:8081/v1) | mock ; ollama.host http://127.0.0.1:11434 model llama3.3:70b keep_alive 30m options{temperature 0.2,num_ctx 3072,num_predict 160} timeout_s 120 history_turns 6 max_response_chars 600 stale_after_s 3.0 history_s 600 queue_size 4 greeting_template true fallback template|none
  code g2_shirt_color/llm.py: load_llm_config, OllamaBackend(/api/chat via _http_json), OpenAICompatBackend, MockBackend, make_backend, build_context(perception,memory,stale_after_s) -> observation_status current|stale|none, build_messages, sanitize, fallback_answer, LlmAgent.ask, AsyncAsker(queue) ; DEFAULT_LLM_CFG mirrors yaml
  greeting rule: _GREETING_RE (hello|hi|hey)[there] + (my name is|my name's|i am|i'm|im) + name ; greeting_name rejects dialogue._NOT_NAMES ; greeting_answer needs observation_status=="current", 1 visible person or YOLO selected_target, measured color (no note, not unknown) -> "Nice to meet you {name}, You have a nice {color} shirt!" meta{"rule":"greeting"}, 0 ms, no backend call ; else normal LLM
  node llm_bridge.py: sub /shirt_color/utterance + /llm/query, perception from /shirt_color/result ; pub /llm/response /llm/status ; answer_tag GREETING|LLM|FALLBACK|ERROR ; --check = warm-up (demo_full.sh waits <=240s, logs llm_check.log)
  demo_full.sh: default starts Llama path; --no-llm skips; warns "only ~N MiB GPU memory free" when model loaded (expected)
  outputs: llm.log, llm_check.log, conversations.jsonl (per run dir) ; dashboard http://127.0.0.1:8080 has ask box
  tests: tests/test_llm.py (default model assert llama3.3:70b; fake Ollama server test overrides llama3.2:3b; 3 greeting tests)
ask from container: ros2 topic pub --once /shirt_color/utterance std_msgs/msg/String "{data: 'Hello, my name is Anna'}" ; ros2 topic echo /llm/response

## GPU BUDGET (48G)
llama3.3:70b ~41.7G | Isaac Sim ~3.5-5G | YOLO ~0.5G | second Isaac instance with Llama loaded -> CUDA error 700 crash. Free: ollama stop llama3.3:70b. Check nvidia-smi before starting anything.

## RULES FOR AGENTS ON THIS PC
- never kill/stop user processes (their sim/gestures app in container); use other UDP ports + remapped ROS topics for tests
- ros2 cmds only inside container (bash -lc)
- float ROS params need float literal (0.0)
- no push; commit with: git -c user.name=PasisHMM -c user.email=<existing repo author email, see git log> commit
- harmless noise: "Failed to create directory /isaac-sim/kit/data/documents", "extension.toml doesn't exist", powersave governor warning
