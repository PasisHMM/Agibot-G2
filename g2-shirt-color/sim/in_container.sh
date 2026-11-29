#!/usr/bin/env bash
# Runs INSIDE the Genie Sim container (geniesim3 or geniesim4). Started by sim/run_sim.sh on the host,
# or by hand after `geniesim docker5.1 into`:   bash /workspace/g2sc/sim/in_container.sh [seconds]
#
# 1. one-time: our own venv (system python3 + ROS Jazzy, --system-site-packages) in our folder
# 2. Isaac Sim scene with people + head camera -> /genie_sim/head_front_camera_rgb   (omni_python)
# 3. our ros2_node.py on that topic, then a simulated utterance "my name is Anna"
# 4. annotated frames + JSON in outputs/sim_run/, sim PNGs in outputs/sim_frames/
# Extra options for the scene go in SIM_ARGS, e.g. SIM_ARGS="--people billboard --billboard a.jpg"
set -e
cd "$(dirname "$0")/.."
G2SC=$(pwd)
SECS=${1:-90}
OUT=outputs/sim_run
mkdir -p "$OUT" outputs/sim_frames
[ -f /opt/ros/jazzy/setup.bash ] && source /opt/ros/jazzy/setup.bash

# --- 1. venv for our node (needs internet once; nothing in AgiBot's files changes)
if [ ! -x .venv-sim/bin/python ]; then
  echo "[in_container] creating .venv-sim (one time)"
  python3 -m venv --system-site-packages .venv-sim
  .venv-sim/bin/python -m pip install -q --upgrade pip
  .venv-sim/bin/python -c "import torch" 2>/dev/null || \
    .venv-sim/bin/python -m pip install -q torch==2.14.0 torchvision==0.29.0 --index-url https://download.pytorch.org/whl/cu130
  .venv-sim/bin/python -m pip install -q ultralytics==8.4.145 lap==0.5.14 pyyaml numpy==2.5.3 opencv-python==5.0.0.93
fi
[ -f models/yolov8n-pose.pt ] || .venv-sim/bin/python scripts/download_models.py

# --- 2. Isaac Sim scene (omni_python = Isaac Sim of this image)
echo "[in_container] starting Isaac Sim scene (first start can take several minutes: shader cache)"
omni_python sim/spawn_people_publish.py --headless --save-every 60 --out outputs/sim_frames \
    --kit-dir /workspace/.kit $SIM_ARGS > "$OUT/sim.log" 2>&1 &
SIM=$!
trap 'kill $SIM $NODE 2>/dev/null || true' EXIT
for i in $(seq 1 900); do
  grep -q "\[g2sc-sim\] running" "$OUT/sim.log" && break
  kill -0 $SIM 2>/dev/null || { echo "Isaac Sim exited:"; tail -30 "$OUT/sim.log"; exit 1; }
  sleep 1
done
grep "\[g2sc-sim\]" "$OUT/sim.log"

echo "[in_container] waiting for the camera topic"
for i in $(seq 1 60); do
  ros2 topic list 2>/dev/null | grep -q /genie_sim/head_front_camera_rgb && break; sleep 1
done
(timeout -s INT -k 3 6 ros2 topic hz /genie_sim/head_front_camera_rgb || true) | grep -m1 "average rate" \
  || echo "WARNING: no camera messages seen (check $OUT/sim.log; PNGs in outputs/sim_frames still work)"

# --- 3. our node
.venv-sim/bin/python ros2_node.py --ros-args -p image_topic:=/genie_sim/head_front_camera_rgb \
    -p mode:=continuous -p every_k:=3 -p save_dir:=$OUT -p save_every:=30 > "$OUT/node.log" 2>&1 &
NODE=$!
for i in $(seq 1 60); do grep -q "ready:" "$OUT/node.log" && break; sleep 1; done
sleep 5
ros2 topic pub --once /shirt_color/utterance std_msgs/msg/String "{data: 'Hi Genie, my name is Anna'}" >/dev/null
sleep 3
echo "--- node"
grep -E "ready|ROBOT:|failed" "$OUT/node.log" | tail -5
echo "[in_container] running for $SECS s more (Ctrl+C to stop) ..."
sleep "$SECS"
echo "--- results in $G2SC/$OUT and $G2SC/outputs/sim_frames"
ls "$OUT" | tail -5
