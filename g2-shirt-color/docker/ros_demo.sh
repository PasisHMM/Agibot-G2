#!/usr/bin/env bash
# End-to-end ROS 2 test inside the g2sc-ros container (no simulator, no robot):
# replay images -> ros2_node.py -> result / sentence / annotated topics + saved frames.
# Usage (inside the container): bash docker/ros_demo.sh [IMAGE_DIR] [MODE]
set -e
source /opt/ros/jazzy/setup.bash
SRC=${1:-outputs/samples}
MODE=${2:-continuous}
OUT=outputs/ros_demo
mkdir -p "$OUT"
TOPIC=/genie_sim/head_front_camera_rgb

python3 replay_publisher.py --source "$SRC" --topic "$TOPIC" --rate 10 --size 640x400 \
    --depth-topic /genie_sim/head_front_camera_depth --depth-m 2.0 > "$OUT/replay.log" 2>&1 &
REPLAY=$!
python3 ros2_node.py --ros-args -p image_topic:=$TOPIC -p depth_topic:=/genie_sim/head_front_camera_depth \
    -p mode:=$MODE -p save_dir:=$OUT -p save_every:=20 > "$OUT/node.log" 2>&1 &
NODE=$!
trap 'kill $REPLAY $NODE 2>/dev/null || true' EXIT

echo "waiting for the node ..."
for i in $(seq 1 60); do grep -q "ready:" "$OUT/node.log" && break; sleep 1; done
sleep 3

echo "--- topic rates (5 s)"
(timeout -s INT -k 3 5 ros2 topic hz /shirt_color/result 2>/dev/null || true) | grep -m2 "average rate" || echo "(no continuous results: mode=$MODE)"

echo "--- voice trigger via /shirt_color/utterance"
timeout -s INT -k 3 10 ros2 topic echo --once /shirt_color/sentence std_msgs/msg/String > "$OUT/sentence.txt" &
ECHO=$!
sleep 1
ros2 topic pub --once /shirt_color/utterance std_msgs/msg/String "{data: 'Hi Genie, hello, my name is Anna'}" > /dev/null
wait $ECHO || true
cat "$OUT/sentence.txt"

echo "--- service trigger /shirt_color/trigger"
timeout -s INT -k 3 15 ros2 service call /shirt_color/trigger std_srvs/srv/Trigger | tail -2

echo "--- last result JSON (shortened)"
timeout -s INT -k 3 5 ros2 topic echo --once --full-length /shirt_color/result std_msgs/msg/String | head -c 700; echo
echo "--- node log"
tail -n 8 "$OUT/node.log"
echo "--- saved files"
ls "$OUT" | tail -n 6
