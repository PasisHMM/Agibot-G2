#!/usr/bin/env bash
# FULL DEMO: Isaac Sim scene -> ROS 2 camera -> YOLO shirt colors -> (local Llama "Packman") -> dashboard.
# Dialogue (g2_shirt_color/intents.py + llm.py): introductions -> Packman greeting presets, "how was your day" ->
# small-talk presets, own-clothes questions -> Llama with camera data, everything else -> Llama WITHOUT camera data.
#
#   inside the Genie Sim container:   cd <repo>/g2-shirt-color && bash sim/demo_full.sh --scene basic
#   on the HOST (starts the container, then runs this inside):   bash sim/demo_full.sh --scene basic
#
# Options
#   --scene NAME|FILE     basic (3 people) | extended (6) | group (5 in view) | distance_eval | path.json
#   --camera-mode M       static | manual | sweep | spin        (default: the scene's mode)
#   --camera K            virtual (default) | mounted (attached to --mount-link) | robot (USD camera prim)
#   --mount-link PRIM     for --camera mounted (default /genie/head_link3; check sim.log "robot link" lines)
#   --mount-offset X,Y,Z  for --camera mounted, offset from the link origin in metres (default 0.1,0,0)
#   --camera-path PRIM    for --camera robot (default /genie/head_link3/head_front_Camera)
#   --lighting P          default | bright | dim | warm | side
#   --pose P              arms_down (default, static lowered arms) | original (asset T-pose)
#   --arm-angle DEG       arms_down: arm angle from vertical, outwards (default 12)
#   --sim-only            only Isaac Sim + camera control (no YOLO, no Llama, no dashboard)
#   --dwell S             sweep: seconds per person
#   --max-fps N           Isaac Sim render limit (default 0 = unlimited; e.g. 60 = more GPU time for Llama, fewer camera frames)
#   --headless            no Isaac Sim window
#   --no-llm              YOLO only (template answers)
#   --model NAME          Ollama model (default from configs/llm.yaml: llama3.3:70b)
#   --ollama-host URL     default $OLLAMA_HOST or http://127.0.0.1:11434
#   --pull-model          download the model through the Ollama API if it is missing (needs internet)
#   --llm-cpu             run Llama on the CPU (frees GPU memory)
#   --dialogue-check      before starting, run scripts/llm_dialogue_check.py against Llama (log: dialogue_check.log)
#   --gesture M           off (default) | dry-run | udp: wave after Packman greetings (udp = g2-gestures sim app)
#   --yolo-device D       auto | cpu | 0
#   --no-dashboard        no browser dashboard;   --dashboard-port N (default 8080)
#   --no-viewer           no rqt_image_view window
#   --record-every N      save a raw + an annotated frame every N processed frames (default 10; 0 = off)
#   --max-frames N        storage limit for saved frames (default 2000)
#   --minutes M           stop after M minutes (default: until Ctrl+C)
#   --check               only run the checks (S0) and exit
# Results: outputs/full_demo_<time>/  (see docs/ISAAC_SIM_LLAMA_LAB_TUTORIAL.md, "Results")
# Ctrl+C stops ONLY the processes this script started, then evaluates the run.

cd "$(dirname "$0")/.." || exit 1
G2SC=$(pwd)
ALL_ARGS=("$@")
SCENE=basic; CAM_MODE=""; CAMERA=virtual; MOUNT_LINK=/genie/head_link3; MOUNT_OFFSET=""; CAMERA_PATH=""
LIGHTING=""; POSE=arms_down; ARM_ANGLE=""; DWELL=""; SIM_ONLY=0
HEADLESS=""; LLM=1; MODEL=""; OLLAMA_URL="${OLLAMA_HOST:-http://127.0.0.1:11434}"; PULL=0; LLM_CPU=0
YOLO_DEVICE=""; DASH=1; DASH_PORT="${G2SC_DASHBOARD_PORT:-8080}"; VIEWER=1; REC_EVERY=10; MAX_FRAMES=2000
MINUTES=0; CHECK_ONLY=0; MAX_FPS=0; DIALOGUE_CHECK=0; GESTURE=off
usage() { sed -n '2,38p' "$0"; }
need() { [ $# -ge 2 ] && [ -n "$2" ] || { echo "option $1 needs a value"; exit 2; }; }
while [ $# -gt 0 ]; do
  case "$1" in
    --scene) need "$@"; SCENE="$2"; shift 2;;
    --camera-mode) need "$@"; CAM_MODE="$2"; shift 2;;
    --camera) need "$@"; CAMERA="$2"; shift 2;;
    --mount-link) need "$@"; MOUNT_LINK="$2"; shift 2;;
    --lighting) need "$@"; LIGHTING="$2"; shift 2;;
    --mount-offset) need "$@"; MOUNT_OFFSET="$2"; shift 2;;
    --camera-path) need "$@"; CAMERA_PATH="$2"; shift 2;;
    --pose) need "$@"; POSE="$2"; shift 2;;
    --arm-angle) need "$@"; ARM_ANGLE="$2"; shift 2;;
    --animation) need "$@"; [ "$2" = none ] && POSE=original || POSE=arms_down; shift 2;;   # old option name
    --sim-only) SIM_ONLY=1; shift;;
    --dwell) need "$@"; DWELL="$2"; shift 2;;
    --max-fps) need "$@"; MAX_FPS="$2"; shift 2;;
    --headless) HEADLESS="--headless"; shift;;
    --no-llm) LLM=0; shift;;
    --model) need "$@"; MODEL="$2"; shift 2;;
    --ollama-host) need "$@"; OLLAMA_URL="$2"; shift 2;;
    --pull-model) PULL=1; shift;;
    --llm-cpu) LLM_CPU=1; shift;;
    --dialogue-check) DIALOGUE_CHECK=1; shift;;
    --gesture) need "$@"; GESTURE="$2"; shift 2;;
    --yolo-device) need "$@"; YOLO_DEVICE="$2"; shift 2;;
    --no-dashboard) DASH=0; shift;;
    --dashboard-port) need "$@"; DASH_PORT="$2"; shift 2;;
    --no-viewer) VIEWER=0; shift;;
    --record-every) need "$@"; REC_EVERY="$2"; shift 2;;
    --max-frames) need "$@"; MAX_FRAMES="$2"; shift 2;;
    --minutes) need "$@"; MINUTES="$2"; shift 2;;
    --check) CHECK_ONLY=1; shift;;
    -h|--help) usage; exit 0;;
    *) echo "unknown option: $1"; usage; exit 2;;
  esac
done
case "$CAM_MODE" in ""|static|manual|sweep|spin) ;; *) echo "--camera-mode must be static|manual|sweep|spin"; exit 2;; esac
case "$GESTURE" in off|dry-run|udp) ;; *) echo "--gesture must be off|dry-run|udp"; exit 2;; esac
case "$CAMERA" in virtual|robot|mounted) ;; *) echo "--camera must be virtual|robot|mounted"; exit 2;; esac
case "$POSE" in arms_down|original) ;; *) echo "--pose must be arms_down|original"; exit 2;; esac
[ "$SIM_ONLY" = 1 ] && { LLM=0; DASH=0; VIEWER=0; }
case "$REC_EVERY$MAX_FRAMES$MINUTES" in *[!0-9]*) echo "--record-every / --max-frames / --minutes need whole numbers"; exit 2;; esac

say()  { echo -e "\033[1;36m[full]\033[0m $*"; }
ok()   { echo -e "\033[1;32m[full] OK\033[0m $*"; }
warn() { echo -e "\033[1;33m[full] WARNING:\033[0m $*"; }
fail() { echo -e "\033[1;31m[full] ERROR:\033[0m $*"; exit 1; }
show_log() { echo "----- last lines of $1 (full log: $G2SC/$1) -----"; tail -n "${2:-40}" "$1" 2>/dev/null; echo "-----"; }

# ------------------------------------------------------------------ host -> container
if [ ! -d /isaac-sim ]; then
  say "HOST detected: starting the Genie Sim container and running the full demo inside it (sim/lab_start.sh)"
  exec bash "$G2SC/sim/lab_start.sh" --demo full "${ALL_ARGS[@]}"
fi

# ------------------------------------------------------------------ S0: checks
TOPIC=/genie_sim/head_front_camera_rgb
STAMP=$(date +%Y%m%d_%H%M%S)
OUT="outputs/full_demo_$STAMP"
[ "$CHECK_ONLY" = 1 ] && OUT="outputs/check_$STAMP"
mkdir -p "$OUT/sim" "$OUT/raw_frames" "$OUT/annotated_frames" || fail "cannot write to $G2SC/outputs (permissions?)"
# ------------------------------------------------------------------ process bookkeeping
declare -A PID CMD TRIES LOGF
ORDER=()
start() {  # start NAME LOG CMD...   (records PID; only these processes are ever stopped)
  local name=$1 log=$2; shift 2
  "$@" >> "$log" 2>&1 &
  PID[$name]=$!; LOGF[$name]=$log; CMD[$name]=$(printf '%q ' "$@"); TRIES[$name]=${TRIES[$name]:-0}
  [[ " ${ORDER[*]} " == *" $name "* ]] || ORDER+=("$name")
}
alive() { [ -n "${PID[$1]:-}" ] && kill -0 "${PID[$1]}" 2>/dev/null; }
cleanup() {
  trap - INT TERM EXIT
  say "stopping the processes started by this script ..."
  for n in "${ORDER[@]}"; do alive "$n" && kill -INT "${PID[$n]}" 2>/dev/null; done
  for i in $(seq 1 15); do   # Isaac Sim needs a few seconds to close
    any=0; for n in "${ORDER[@]}"; do alive "$n" && any=1; done; [ $any = 0 ] && break; sleep 1
  done
  for n in "${ORDER[@]}"; do alive "$n" && { kill -TERM "${PID[$n]}" 2>/dev/null; sleep 1; kill -KILL "${PID[$n]}" 2>/dev/null; }; done
  for f in scene_config.json ground_truth.json scene_inventory.json; do [ -f "$OUT/sim/$f" ] && cp "$OUT/sim/$f" "$OUT/$f"; done
  if [ -n "${PY:-}" ] && [ -s "$OUT/perception.jsonl" ] && [ -s "$OUT/sim/camera_state.jsonl" ]; then
    $PY scripts/evaluate_sim.py "$OUT" > "$OUT/evaluation.log" 2>&1 && say "evaluation: $(tr -d '\n' < "$OUT/evaluation_summary.json" | head -c 300) ..." \
      || warn "evaluation failed (see $OUT/evaluation.log)"
  fi
  say "results: $G2SC/$OUT    (export: bash sim/export_run.sh $OUT)"
}
trap cleanup INT TERM EXIT
printf '%q ' "$0" "${ALL_ARGS[@]}" > "$OUT/command.txt"; echo >> "$OUT/command.txt"
say "S0 environment checks (output folder: $G2SC/$OUT)"
command -v omni_python >/dev/null || fail "omni_python not found: this does not look like the Genie Sim container"
[ -f sim/spawn_people_publish.py ] && [ -f ros2_node.py ] && [ -f llm_bridge.py ] || fail "project files missing in $G2SC (git pull / checkout the feature branch?)"
SCENE_FILE=$(python3 -c "import sys; sys.path.insert(0,'sim'); import scenes; print(scenes.scene_path(sys.argv[1]))" "$SCENE" 2>&1) \
  || fail "scene: $SCENE_FILE"
python3 -c "import sys; sys.path.insert(0,'sim'); import scenes; s=scenes.load_scene(sys.argv[1]); print('       scene', s['name'], '-', len(s['people']), 'people:', ', '.join(f\"{p['color']} {p['distance_m']} m/{p['angle_deg']:g} deg\" for p in s['people']))" "$SCENE" \
  || fail "scene $SCENE is invalid (see the message above)"
source /opt/ros/jazzy/setup.bash 2>/dev/null
command -v ros2 >/dev/null || fail "ros2 not found (ROS 2 Jazzy missing in this container?)"
ok "container, Isaac Sim python, ROS 2 $(printenv ROS_DISTRO), RMW ${RMW_IMPLEMENTATION:-default}"
if command -v nvidia-smi >/dev/null; then
  GPU=$(nvidia-smi --query-gpu=name,memory.total,memory.used,driver_version --format=csv,noheader 2>&1 | head -1)
  ok "GPU: $GPU"
  FREE_MB=$(nvidia-smi --query-gpu=memory.free --format=csv,noheader,nounits 2>/dev/null | head -1 | tr -dc 0-9)
  if [ -n "$FREE_MB" ] && [ "$LLM" = 1 ] && [ "$LLM_CPU" = 0 ] && [ "$FREE_MB" -lt 12000 ]; then
    warn "only ${FREE_MB} MiB GPU memory free; Isaac Sim + YOLO + Llama may not fit. Fallback: --llm-cpu (or --yolo-device cpu)"
  fi
else
  warn "nvidia-smi not available in the container; GPU use is checked again through torch below"
fi
if [ -z "$HEADLESS" ] && [ -z "${DISPLAY:-}" ]; then
  warn "no DISPLAY in this terminal -> Isaac Sim runs headless (start the container with a window for the GUI)"
  HEADLESS="--headless"; VIEWER=0
fi
if [ ! -x .venv-sim/bin/python ]; then
  say "one-time setup of our Python environment (a few minutes, needs internet) ..."
  bash sim/setup_venv.sh || fail "setup_venv.sh failed (see the lines above)"
fi
PY=.venv-sim/bin/python
$PY -c "import ultralytics, rclpy, cv2, yaml" 2>"$OUT/deps_check.log" || {
  cat "$OUT/deps_check.log"
  fail "Python dependencies missing in .venv-sim (see above). Not deleting anything automatically; to rebuild:
       mv .venv-sim .venv-sim.old && bash sim/setup_venv.sh"; }
ok "Python environment .venv-sim (ultralytics, rclpy, cv2, yaml)"
[ -f models/yolov8n-pose.pt ] || { say "downloading the YOLO model ..."; $PY scripts/download_models.py || fail "model download failed (internet?)"; }
ok "YOLO weights models/yolov8n-pose.pt"
$PY scripts/collect_env.py "$OUT" --python "$PY" | sed 's/^/       /'

LLM_OK=0
LLM_ARGS=(--host "$OLLAMA_URL"); [ -n "$MODEL" ] && LLM_ARGS+=(--model "$MODEL"); [ "$LLM_CPU" = 1 ] && LLM_ARGS+=(--cpu)
if [ "$LLM" = 1 ]; then
  MODEL_NAME=${MODEL:-$($PY -c "from g2_shirt_color.llm import load_llm_config as l; print(l()['ollama']['model'])")}
  TAGS=$($PY - "$OLLAMA_URL" <<'EOF' 2>&1
import json, sys, urllib.request
try:
    d = json.load(urllib.request.urlopen(sys.argv[1].rstrip("/") + "/api/tags", timeout=4))
    print(" ".join(m["name"] for m in d.get("models", [])))
except Exception as e:
    print("UNREACHABLE", e)
EOF
)
  if [[ "$TAGS" == UNREACHABLE* ]]; then
    warn "Ollama not reachable at $OLLAMA_URL ($TAGS)
         -> continuing: the LLM bridge answers with the template fallback. Start Ollama on the HOST:
            OLLAMA_HOST=127.0.0.1:11434 ollama serve      (see the tutorial, S8)"
  else
    if ! tr ' ' '\n' <<<"$TAGS" | grep -qxF -e "$MODEL_NAME" -e "$MODEL_NAME:latest"; then
      if [ "$PULL" = 1 ]; then
        say "pulling $MODEL_NAME through the Ollama API (2-43 GB, needs internet) ..."
        $PY - "$OLLAMA_URL" "$MODEL_NAME" <<'EOF' || warn "pull failed"
import json, sys, urllib.request
req = urllib.request.Request(sys.argv[1].rstrip("/") + "/api/pull", json.dumps({"model": sys.argv[2], "stream": False}).encode(),
                             {"Content-Type": "application/json"})
print(json.load(urllib.request.urlopen(req, timeout=1800)))
EOF
      else
        warn "Ollama is up but model $MODEL_NAME is not pulled (have: ${TAGS:-none}). On the HOST: ollama pull $MODEL_NAME
         (or rerun with --pull-model). Continuing with the template fallback."
      fi
    fi
    say "warming up $MODEL_NAME (loads the model; first time 10-120 s) ..."
    if timeout 240 $PY llm_bridge.py --check "${LLM_ARGS[@]}" > "$OUT/llm_check.log" 2>&1; then
      LLM_OK=1; ok "Llama: $(grep -m1 'ROBOT' "$OUT/llm_check.log")"
      if [ "$DIALOGUE_CHECK" = 1 ]; then
        say "Packman dialogue check against the real model (a few minutes) ..."
        DC_ARGS=(--host "$OLLAMA_URL"); [ -n "$MODEL" ] && DC_ARGS+=(--model "$MODEL")
        timeout 900 $PY scripts/llm_dialogue_check.py "${DC_ARGS[@]}" > "$OUT/dialogue_check.log" 2>&1
        grep -E "^RESULT|=+ RESULT" "$OUT/dialogue_check.log" | tail -1
        grep -E "^FAIL " "$OUT/dialogue_check.log" | head -10
      fi
    else
      show_log "$OUT/llm_check.log" 20; warn "Llama check failed -> template fallback answers (perception is not affected)"
    fi
  fi
else
  say "LLM disabled (--no-llm): YOLO + template answers only"
fi
if [ "$CHECK_ONLY" = 1 ]; then ok "checks finished (no demo started). Details: $G2SC/$OUT"; exit 0; fi


# only our own leftovers from an earlier run (same project folder) are stopped
for pat in spawn_people_publish.py ros2_node.py llm_bridge.py dashboard.py camera_bridge.py; do
  for p in $(pgrep -f "$pat" 2>/dev/null); do
    [ "$(readlink "/proc/$p/cwd" 2>/dev/null)" = "$G2SC" ] && [ "$p" != $$ ] && { warn "stopping leftover $pat (pid $p) of an earlier run"; kill -INT "$p" 2>/dev/null; }
  done
done
sleep 1
ros2 daemon stop >/dev/null 2>&1; ros2 daemon start >/dev/null 2>&1   # fresh topic list

# ------------------------------------------------------------------ S1-S3: Isaac Sim
SIM_ARGS=(--scene "$SCENE" --camera "$CAMERA" --mount-link "$MOUNT_LINK" --pose "$POSE"
          --kit-dir /workspace/.kit --out "$OUT/sim" --max-fps "$MAX_FPS")
[ -n "$HEADLESS" ] && SIM_ARGS+=(--headless)
[ -n "$MOUNT_OFFSET" ] && SIM_ARGS+=(--mount-offset "$MOUNT_OFFSET")
[ -n "$CAMERA_PATH" ] && SIM_ARGS+=(--camera-path "$CAMERA_PATH")
[ -n "$ARM_ANGLE" ] && SIM_ARGS+=(--arm-angle "$ARM_ANGLE")
[ -n "$CAM_MODE" ] && SIM_ARGS+=(--cam-motion "$CAM_MODE")
[ -n "$LIGHTING" ] && SIM_ARGS+=(--lighting "$LIGHTING")
[ -n "$DWELL" ] && SIM_ARGS+=(--dwell "$DWELL")
say "S1 starting Isaac Sim (first start builds the shader cache: up to 15 min) ..."
start sim "$OUT/sim.log" bash sim/omni_run.sh sim/spawn_people_publish.py "${SIM_ARGS[@]}"
for i in $(seq 1 1200); do
  grep -q "\[g2sc-sim\] running" "$OUT/sim.log" 2>/dev/null && break
  alive sim || { show_log "$OUT/sim.log" 60; fail "Isaac Sim stopped during start"; }
  [ $((i % 30)) -eq 0 ] && say "   ... still starting ($i s)"
  sleep 1
done
grep -q "\[g2sc-sim\] running" "$OUT/sim.log" || { show_log "$OUT/sim.log" 60; fail "Isaac Sim did not finish starting in 20 min"; }
grep "\[g2sc-sim\]" "$OUT/sim.log" | sed 's/^/       /'
grep -q "could not load any of" "$OUT/sim.log" && warn "some characters did not load (internet / asset paths); see above"
grep -q "DEGRADED MODE" "$OUT/sim.log" && warn "arms-down pose not applied to every character (T-pose kept for those; demo continues). Details: sim.log 'pose' lines"
grep -q "ROS 2 publishing FAILED" "$OUT/sim.log" && fail "Isaac Sim could not publish the camera (see $OUT/sim.log); offline fallback: tutorial S4"
ok "S1-S3 Isaac Sim scene running"

say "S4 waiting for camera frames on $TOPIC ..."
CAM_OK=0
for i in $(seq 1 12); do
  RATE=$(timeout -s INT -k 2 6 ros2 topic hz "$TOPIC" 2>/dev/null | grep -m1 "average rate")
  [ -n "$RATE" ] && { ok "S4 camera topic: $RATE"; CAM_OK=1; break; }
  alive sim || { show_log "$OUT/sim.log" 60; fail "Isaac Sim stopped"; }
done
if [ "$CAM_OK" = 0 ]; then   # ros2 topic hz may fail on QoS only: try one best-effort message
  timeout 15 ros2 topic echo --once --qos-reliability best_effort --no-arr "$TOPIC" 2>/dev/null | grep -q "height" \
    && { ok "S4 camera topic delivers images (best effort)"; CAM_OK=1; }
fi
[ "$CAM_OK" = 1 ] || warn "no images seen on $TOPIC after ~85 s (ros2 topic list; QoS/RMW: tutorial troubleshooting). Continuing; perception below shows whether frames arrive"
CAM_STATE=$(python3 camera_teleop.py state 2>&1 | tr -d '\n' | head -c 400)
[[ "$CAM_STATE" == *'"mode"'* ]] && ok "camera control (UDP 47110) answers: $(echo "$CAM_STATE" | grep -o '"camera_kind": *"[a-z]*"') $(echo "$CAM_STATE" | grep -o '"yaw_deg": *[0-9.]*')" \
  || warn "camera control does not answer on UDP 127.0.0.1:47110 ($CAM_STATE)"

if [ "$SIM_ONLY" = 1 ]; then
  start camera_bridge "$OUT/camera_bridge.log" $PY sim/camera_bridge.py
  cat <<EOF2

=========================================================================================
 SIM ONLY   scene=$SCENE camera=$CAMERA pose=$POSE  (no YOLO / Llama / dashboard)
 Camera     python3 camera_teleop.py   |   ros2 topic pub --once /g2sc/camera/cmd std_msgs/msg/String "{data: 'left 30'}"
 View       ros2 run rqt_image_view rqt_image_view $TOPIC
 Results    $G2SC/$OUT        Stop: Ctrl+C
=========================================================================================
EOF2
  while alive sim; do sleep 2; done
  say "Isaac Sim was closed or stopped"; show_log "$OUT/sim.log" 20
  exit 0
fi

# ------------------------------------------------------------------ S5: YOLO
NODE_ARGS=(-p image_topic:="$TOPIC" -p mode:=continuous -p every_k:=2 -p source:=isaac_sim
           -p save_dir:="$OUT/annotated_frames" -p save_every:="$REC_EVERY" -p raw_dir:="$OUT/raw_frames"
           -p raw_every:="$REC_EVERY" -p perception_log:="$OUT/perception.jsonl" -p metrics_csv:="$OUT/metrics.csv"
           -p max_saved_frames:="$MAX_FRAMES" -p respond_to_utterance:=$([ "$LLM" = 1 ] && echo false || echo true))
[ -n "$YOLO_DEVICE" ] && NODE_ARGS+=(-p device:="$YOLO_DEVICE")
say "S5 starting YOLO (ros2_node.py) ..."
start yolo "$OUT/yolo.log" $PY ros2_node.py --ros-args "${NODE_ARGS[@]}"
for i in $(seq 1 120); do grep -q "ready:" "$OUT/yolo.log" 2>/dev/null && break; alive yolo || break; sleep 1; done
grep -q "ready:" "$OUT/yolo.log" || { show_log "$OUT/yolo.log" 60; fail "YOLO node did not start"; }
grep -m1 "YOLO device" "$OUT/yolo.log" | sed 's/.*\] /       /'
for i in $(seq 1 30); do grep -q "first frame" "$OUT/yolo.log" 2>/dev/null && break; sleep 1; done
grep -m1 "first frame" "$OUT/yolo.log" | sed 's/.*\] /       /'
grep -q "BLACK FRAME" "$OUT/yolo.log" && warn "camera frames are black (renderer / Kit token / lighting); see the tutorial troubleshooting"
for i in $(seq 1 30); do [ -s "$OUT/perception.jsonl" ] && break; sleep 1; done
[ -s "$OUT/perception.jsonl" ] && ok "S5 perception results: $(tail -1 "$OUT/perception.jsonl" | $PY -c "import json,sys; d=json.loads(sys.stdin.read()); print(d['num_visible'], 'people:', [p['shirt_color'] for p in d['visible_people']], 'fps', d['fps'])")" \
  || { show_log "$OUT/yolo.log" 40; warn "no perception results after 30 s (node keeps running)"; }

# ------------------------------------------------------------------ S7/S8/S9/S6: camera bridge, Llama, dashboard
start camera_bridge "$OUT/camera_bridge.log" $PY sim/camera_bridge.py
if [ "$LLM" = 1 ]; then
  say "S8 starting the Llama bridge (backend $OLLAMA_URL, ok=$LLM_OK) ..."
  start llm "$OUT/llm.log" $PY llm_bridge.py --log "$OUT/conversations.jsonl" --gesture "$GESTURE" "${LLM_ARGS[@]}"
  for i in $(seq 1 30); do grep -q "llm bridge ready" "$OUT/llm.log" 2>/dev/null && break; alive llm || break; sleep 1; done
  grep -q "llm bridge ready" "$OUT/llm.log" && ok "S8 $(grep -m1 'llm bridge ready' "$OUT/llm.log" | sed 's/.*\] //')" \
    || { show_log "$OUT/llm.log" 30; warn "LLM bridge did not start; YOLO keeps running"; }
fi
if [ "$DASH" = 1 ]; then
  start dashboard "$OUT/dashboard.log" $PY dashboard.py --port "$DASH_PORT"
  for i in $(seq 1 20); do grep -q "dashboard:" "$OUT/dashboard.log" 2>/dev/null && break; alive dashboard || break; sleep 1; done
  grep -q "dashboard:" "$OUT/dashboard.log" && ok "S6 dashboard: http://127.0.0.1:$DASH_PORT" \
    || { show_log "$OUT/dashboard.log" 30; warn "dashboard did not start (use rqt_image_view /shirt_color/annotated)"; }
fi
if [ "$VIEWER" = 1 ] && [ -z "$HEADLESS" ] && ros2 pkg prefix rqt_image_view >/dev/null 2>&1; then
  start viewer "$OUT/viewer.log" ros2 run rqt_image_view rqt_image_view /shirt_color/annotated
fi

cat <<EOF

=========================================================================================
 RUNNING   scene=$SCENE camera=$CAMERA pose=$POSE mode=${CAM_MODE:-scene default}  LLM=$([ "$LLM" = 1 ] && echo "on (ready=$LLM_OK)" || echo off)
 Dashboard        http://127.0.0.1:$DASH_PORT$([ "$DASH" = 1 ] || echo "  (disabled)")
 Camera control   python3 camera_teleop.py          (keys A/D/W/S, R reset, Space pause, M/G/O/T modes)
                  ros2 topic pub --once /g2sc/camera/cmd std_msgs/msg/String "{data: 'left 30'}"
 Ask Packman      dashboard question box, or: ros2 topic pub --once /shirt_color/utterance std_msgs/msg/String "{data: 'Hi, my name is Anna'}"
                  try: 'How was your day?'  'What color is my shirt?'  'Who is Donald Trump?'  'Tell me a joke.'
                  llm.log tags: GREETING / PRESET (fixed answers) | LLM (Llama) | FALLBACK
                  ros2 topic echo /llm/response
 Topics           $TOPIC  /shirt_color/annotated  /shirt_color/result  /llm/response  /llm/status
 Logs / results   $G2SC/$OUT
 Stop             Ctrl+C (stops only what this script started)
=========================================================================================
EOF

# ------------------------------------------------------------------ watchdog
START_T=$(date +%s)
while alive sim; do
  for n in yolo llm dashboard camera_bridge; do
    [ -n "${PID[$n]:-}" ] || continue
    if ! alive "$n"; then
      if [ "${TRIES[$n]}" -lt 3 ]; then
        TRIES[$n]=$((TRIES[$n] + 1))
        warn "$n stopped; restarting ($((TRIES[$n]))/3). Its last output:"; show_log "${LOGF[$n]}" 25
        echo "=== restart $((TRIES[$n])) $(date) ===" >> "${LOGF[$n]}"
        # shellcheck disable=SC2086
        "${BASH}" -c "exec ${CMD[$n]}" >> "${LOGF[$n]}" 2>&1 &   # CMD is printf %q quoted
        PID[$n]=$!
      elif [ "${TRIES[$n]}" -eq 3 ]; then
        TRIES[$n]=4; warn "$n failed 3 times; giving up on it (others keep running). Log: ${LOGF[$n]}"
      fi
    fi
  done
  if [ "$MINUTES" != 0 ] && [ $(( $(date +%s) - START_T )) -ge $((MINUTES * 60)) ]; then
    say "time limit of $MINUTES min reached"; break
  fi
  sleep 2
done
alive sim || { say "Isaac Sim was closed or stopped:"; show_log "$OUT/sim.log" 20; }
