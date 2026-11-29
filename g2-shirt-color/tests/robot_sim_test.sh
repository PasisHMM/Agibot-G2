#!/usr/bin/env bash
# Robot dry run on a PC, inside the g2sc-ros container (Linux, Python 3.12), with a FAKE agibot_gdk:
#   docker run --rm -v "${PWD}:/ws/g2-shirt-color" g2sc-ros:jazzy bash tests/robot_sim_test.sh
# Exercises: check_robot.py, install.sh (--use-grasp-venv with the container venv as stand-in),
# run_robot.sh -> g2_app.py --source g2 with ASR + TTS, browser endpoints, results log.
set -e
export HOME=/tmp/fakehome
mkdir -p "$HOME/app/gdk/scripts"
echo 'export FAKE_ROBOT_ENV=1' > "$HOME/app/env.sh"
echo 'export PYTHONPATH=/ws/g2-shirt-color/tests/fake_gdk:$PYTHONPATH' > "$HOME/app/gdk/scripts/env.sh"
WORK=/tmp/robotcopy
rm -rf "$WORK"; mkdir -p "$WORK"
python3 robot/make_bundle.py >/dev/null
tar xzf outputs/g2-shirt-color-robot.tar.gz -C "$WORK"
cd "$WORK/g2-shirt-color"
source "$HOME/app/gdk/scripts/env.sh"

echo "=== check_robot.py"
python3 robot/check_robot.py --grasp-venv /opt/g2sc --speech --out /tmp/check > /tmp/check.log 2>&1
grep -E "^\| (guess|os|python|torch|ultralytics|cuda_available|import|gdk_init|kHeadColor|func_status|speech_test) " /tmp/check/robot_check.md | cut -c1-160

echo "=== install.sh (variant A)"
bash robot/install.sh --use-grasp-venv /opt/g2sc 2>&1 | grep -vE "WARNING|Ultralytics|yolo settings|^$"

echo "=== run_robot.sh with fake ASR"
export FAKE_GDK_ASR_FILE=/tmp/asr.txt
sed -i 's/^EVERY=.*/EVERY=1/' robot/robot.env
bash robot/run_robot.sh > /tmp/app.log 2>&1 &
APP=$!
for i in $(seq 1 60); do grep -q "^ready" /tmp/app.log && break; sleep 1; done
sleep 2
echo "Hi Genie, hello, my name is Anna" > /tmp/asr.txt
sleep 4
curl -s -X POST -H 'Content-Type: application/json' -d '{"text":"I am Jonas"}' http://127.0.0.1:5001/trigger >/dev/null
sleep 4
echo "--- app log"
grep -E "ready|\[asr\]|\[web\]|ROBOT:|fake play_tts|failed|Error" /tmp/app.log | cut -c1-160
echo "--- /result"
curl -s http://127.0.0.1:5001/result | head -c 200; echo
echo "--- stream bytes in 2 s"
(curl -s -m 2 http://127.0.0.1:5001/stream || true) | wc -c
echo "--- results.jsonl lines: $(wc -l < outputs/robot/results.jsonl)"
kill $APP 2>/dev/null || true
