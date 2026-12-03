#!/usr/bin/env bash
# ONE COMMAND demo, run INSIDE the Genie Sim container (prompt isaac-sim@...):
#
#   cd /workspace/Agibot-G2/g2-shirt-color && bash sim/demo_around.sh
#
# What it does, in this order:
#   0. checks: inside the container, Isaac Sim + ROS 2 present, our venv + models (creates them if missing),
#      DISPLAY for the window, stops leftovers of an earlier run, restarts the ROS 2 daemon
#   1. Isaac Sim: G2 robot + 3 people standing AROUND it (red 1.5 m, blue 2.0 m, green 2.5 m, 120 deg apart);
#      the head camera (and robot) turns from person to person: stays --dwell s on each, then turns
#   2. waits until the camera topic /genie_sim/head_front_camera_rgb really sends images
#   3. starts our ros2_node.py (YOLO-pose + torso/color module), waits for "ready"
#   4. optional live view of the annotated image (rqt_image_view, if installed)
#   5. each time the camera arrives at a person, says "Hi Genie, my name is <Name>" on /shirt_color/utterance
#      and prints the robot's answer
#   Ctrl+C (or closing the Isaac Sim window) stops everything cleanly.
#
# Options:  --headless          no Isaac Sim window (e.g. over SSH)
#           --dwell S           seconds per person (default 10)
#           --minutes M         stop automatically after M minutes (default: run until Ctrl+C)
#           --no-viewer         do not open rqt_image_view
#           --spin              turn continuously instead of stopping at each person
# Results:  outputs/demo_<time>/  (sim.log, node.log, answers.txt, annotated frames in node/)

# no "set -e": every step checks its own result and explains what went wrong
cd "$(dirname "$0")/.." || exit 1
G2SC=$(pwd)
HEADLESS=""; DWELL=10; MINUTES=0; VIEWER=1; MOTION=sweep
while [ $# -gt 0 ]; do
  case "$1" in
    --headless) HEADLESS="--headless"; shift;;
    --dwell) DWELL="$2"; shift 2;;
    --minutes) MINUTES="$2"; shift 2;;
    --no-viewer) VIEWER=0; shift;;
    --spin) MOTION=spin; shift;;
    -h|--help) sed -n '2,25p' "$0"; exit 0;;
    *) echo "unknown option: $1 (see --help)"; exit 1;;
  esac
done

say()  { echo -e "\033[1;36m[demo]\033[0m $*"; }
fail() { echo -e "\033[1;31m[demo] ERROR:\033[0m $*"; exit 1; }
TOPIC=/genie_sim/head_front_camera_rgb
OUT="outputs/demo_$(date +%Y%m%d_%H%M%S)"
PIDS=()

cleanup() {
  trap - INT TERM EXIT
  say "stopping ..."
  for p in "${PIDS[@]}"; do kill "$p" 2>/dev/null; done
  sleep 2
  for p in "${PIDS[@]}"; do kill -9 "$p" 2>/dev/null; done
  pkill -f "sim/spawn_people_publish.py" 2>/dev/null
  pkill -f "ros2_node.py --ros-args" 2>/dev/null
  pkill -f "tail -n 0 -F $OUT" 2>/dev/null
  say "results: $G2SC/$OUT"
  [ -s "$OUT/answers.txt" ] && { say "robot answers:"; cat "$OUT/answers.txt"; }
}
trap cleanup INT TERM EXIT

# ------------------------------------------------------------------ 0. checks
[ -d /isaac-sim ] && command -v omni_python >/dev/null \
  || fail "run this INSIDE the Genie Sim container: on the host 'geniesim docker5.1 into', then
       cd /workspace/Agibot-G2/g2-shirt-color && bash sim/demo_around.sh"
[ -f sim/spawn_people_publish.py ] && [ -f ros2_node.py ] || fail "files missing in $G2SC (git pull?)"
source /opt/ros/jazzy/setup.bash 2>/dev/null
command -v ros2 >/dev/null || fail "ros2 not found (ROS 2 Jazzy missing in this container?)"
mkdir -p "$OUT/node" || fail "cannot write to $G2SC/outputs"
say "output folder: $G2SC/$OUT"

if [ -z "$HEADLESS" ] && [ -z "${DISPLAY:-}" ]; then
  say "no DISPLAY in this terminal -> running Isaac Sim headless (start the container without --headless for a window)"
  HEADLESS="--headless"
fi

say "stopping leftovers from an earlier run (only our own processes) ..."
pkill -f "sim/spawn_people_publish.py" 2>/dev/null && sleep 3
pkill -f "ros2_node.py --ros-args" 2>/dev/null
ros2 daemon stop >/dev/null 2>&1; ros2 daemon start >/dev/null 2>&1   # avoids stale topic lists

if [ ! -x .venv-sim/bin/python ]; then
  say "one-time setup of our Python environment (a few minutes, needs internet) ..."
  bash sim/setup_venv.sh || fail "setup_venv.sh failed (see the lines above)"
fi
.venv-sim/bin/python -c "import ultralytics, rclpy, cv2" 2>/dev/null \
  || { say "repairing the Python environment ..."; rm -rf .venv-sim; bash sim/setup_venv.sh || fail "setup_venv.sh failed"; }
if [ ! -f models/yolov8n-pose.pt ]; then
  say "downloading the YOLO model ..."
  .venv-sim/bin/python scripts/download_models.py || fail "model download failed (internet?)"
fi

# ------------------------------------------------------------------ 1. Isaac Sim scene
say "1/4 starting Isaac Sim: robot + 3 people around it (first start can take several minutes) ..."
SIM_MOTION=(--cam-motion "$MOTION" --dwell "$DWELL")
bash sim/omni_run.sh sim/spawn_people_publish.py $HEADLESS --layout around "${SIM_MOTION[@]}" \
    --kit-dir /workspace/.kit --out "$OUT/sim" > "$OUT/sim.log" 2>&1 &
SIM=$!; PIDS+=("$SIM")
for i in $(seq 1 1200); do
  grep -q "\[g2sc-sim\] running" "$OUT/sim.log" 2>/dev/null && break
  kill -0 "$SIM" 2>/dev/null || { tail -25 "$OUT/sim.log"; fail "Isaac Sim stopped during start (log: $OUT/sim.log)"; }
  [ $((i % 30)) -eq 0 ] && say "   ... still starting ($i s)"
  sleep 1
done
grep -q "\[g2sc-sim\] running" "$OUT/sim.log" || fail "Isaac Sim did not finish starting in 20 min"
grep "\[g2sc-sim\]" "$OUT/sim.log" | sed 's/^/        /'
grep -q "ROS 2 publishing FAILED" "$OUT/sim.log" && fail "Isaac Sim could not publish the camera (see $OUT/sim.log)"

# ------------------------------------------------------------------ 2. camera topic
say "2/4 waiting for camera images on $TOPIC ..."
OK=0
for i in $(seq 1 12); do
  RATE=$(timeout -s INT -k 2 6 ros2 topic hz "$TOPIC" 2>/dev/null | grep -m1 "average rate")
  [ -n "$RATE" ] && { say "   camera: $RATE"; OK=1; break; }
  kill -0 "$SIM" 2>/dev/null || fail "Isaac Sim stopped (log: $OUT/sim.log)"
done
[ "$OK" = 1 ] || fail "no images on $TOPIC after 60 s (check: ros2 topic list; log: $OUT/sim.log)"

# ------------------------------------------------------------------ 3. our node
say "3/4 starting our model (YOLO-pose + shirt color) ..."
.venv-sim/bin/python ros2_node.py --ros-args -p image_topic:="$TOPIC" -p mode:=continuous -p every_k:=3 \
    -p save_dir:="$OUT/node" -p save_every:=15 > "$OUT/node.log" 2>&1 &
NODE=$!; PIDS+=("$NODE")
for i in $(seq 1 120); do
  grep -q "ready:" "$OUT/node.log" 2>/dev/null && break
  kill -0 "$NODE" 2>/dev/null || { tail -25 "$OUT/node.log"; fail "our node stopped (log: $OUT/node.log)"; }
  sleep 1
done
grep -q "ready:" "$OUT/node.log" || fail "our node did not get ready in 2 min (log: $OUT/node.log)"
say "   node ready"

if [ "$VIEWER" = 1 ] && [ -z "$HEADLESS" ] && ros2 pkg prefix rqt_image_view >/dev/null 2>&1; then
  ros2 run rqt_image_view rqt_image_view /shirt_color/annotated > "$OUT/viewer.log" 2>&1 &
  PIDS+=("$!"); say "   live view: rqt_image_view /shirt_color/annotated"
else
  say "   (no live viewer: annotated frames are saved to $OUT/node/)"
fi

# ------------------------------------------------------------------ 4. greetings + answers
say "4/4 running. The camera turns from person to person; each time it arrives, someone says hello."
say "    Stop with Ctrl+C or by closing the Isaac Sim window."
tail -n 0 -F "$OUT/node.log" 2>/dev/null | grep --line-buffered "ROBOT:" \
  | sed -u 's/.*ROBOT: /ROBOT: /' | tee -a "$OUT/answers.txt" &
PIDS+=("$!")

NAMES=(Anna Max Lena Jonas Mia Paul)
n=0
greet() {
  local name=${NAMES[$((n % ${#NAMES[@]}))]}; n=$((n + 1))
  sleep 2   # let the camera settle on the person
  timeout 10 ros2 topic pub --once -w 1 /shirt_color/utterance std_msgs/msg/String \
      "{data: 'Hi Genie, my name is $name'}" >/dev/null 2>&1 \
    && say "   said: \"Hi Genie, my name is $name\"" || say "   (utterance not delivered)"
}

greet   # first hello right away (the camera is already looking at someone)
START=$(date +%s)
if [ "$MOTION" = sweep ]; then
  # react to the sim's "looking at person ..." lines
  tail -n 0 -F "$OUT/sim.log" 2>/dev/null | grep --line-buffered "looking at person" | while read -r line; do
    say "   camera ${line#*\] }"
    greet
  done &
  PIDS+=("$!")
else
  ( while true; do sleep "$DWELL"; greet; done ) &
  PIDS+=("$!")
fi

while kill -0 "$SIM" 2>/dev/null && kill -0 "$NODE" 2>/dev/null; do
  if [ "$MINUTES" != 0 ] && [ $(( $(date +%s) - START )) -ge $((MINUTES * 60)) ]; then
    say "time limit of $MINUTES min reached"; break
  fi
  sleep 2
done
kill -0 "$SIM" 2>/dev/null || say "Isaac Sim was closed"
kill -0 "$NODE" 2>/dev/null || { say "our node stopped:"; tail -10 "$OUT/node.log"; }
