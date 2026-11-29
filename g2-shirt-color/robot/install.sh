#!/usr/bin/env bash
# Install G2 Shirt Color on the robot. OFFLINE, no sudo, does NOT touch the grasp demo or ~/app.
#
#   bash robot/install.sh --use-grasp-venv ~/G2-robot-grasp-demo/.venv   # A: reuse that venv read-only
#   bash robot/install.sh --own-venv ~/G2-robot-grasp-demo/wheelhouse      # B: own .venv from wheelhouses
#   add --service to also install the systemd user service (not enabled for autostart by default)
#
# A installs nothing at all: our code runs with the grasp demo's Python (torch, ultralytics 8.4.145).
#   Tracking is switched off automatically if `lap` is missing there (no smoothing in continuous mode).
# B creates g2-shirt-color/.venv and installs with --no-index from the grasp demo wheelhouse (torch,
#   opencv, numpy) plus robot/wheelhouse (ultralytics, lap, pyyaml; see make_wheelhouse.sh).
set -e
HERE="$(cd "$(dirname "$0")/.." && pwd)"      # the g2-shirt-color folder
MODE=""; SRC=""; SERVICE=0
while [ $# -gt 0 ]; do
  case "$1" in
    --use-grasp-venv) MODE=grasp; SRC="$2"; shift 2;;
    --own-venv) MODE=own; SRC="$2"; shift 2;;
    --service) SERVICE=1; shift;;
    *) echo "unknown option $1"; exit 1;;
  esac
done
[ -n "$MODE" ] || { echo "choose --use-grasp-venv PATH or --own-venv GRASP_WHEELHOUSE"; exit 1; }
SRC="${SRC/#\~/$HOME}"

if [ "$MODE" = grasp ]; then
  PY="$SRC/bin/python3"
  [ -x "$PY" ] || { echo "no python at $PY"; exit 1; }
else
  [ -d "$SRC" ] || { echo "no wheelhouse at $SRC"; exit 1; }
  python3 -m venv "$HERE/.venv"
  PY="$HERE/.venv/bin/python3"
  "$PY" -m pip install --no-index --find-links "$SRC" --find-links "$HERE/robot/wheelhouse" \
      torch torchvision opencv-python numpy ultralytics==8.4.145 lap pyyaml
fi
echo "PYTHON=$PY" > "$HERE/robot/python.conf"
echo "using $PY"

[ -f "$HERE/models/yolov8n-pose.pt" ] || { echo "models/yolov8n-pose.pt missing - copy the models folder"; exit 1; }
cd "$HERE"
mkdir -p outputs/robot
YOLO_OFFLINE=1 YOLO_AUTOINSTALL=false YOLO_CONFIG_DIR="$HERE/outputs/.ultralytics" "$PY" robot/selftest.py

[ -f robot/robot.env ] || cp robot/robot.env.example robot/robot.env
chmod +x robot/*.sh

if [ "$SERVICE" = 1 ]; then
  mkdir -p "$HOME/.config/systemd/user"
  sed "s#@HERE@#$HERE#g" robot/g2-shirt-color.service > "$HOME/.config/systemd/user/g2-shirt-color.service"
  systemctl --user daemon-reload
  echo "service installed. Start:  systemctl --user start g2-shirt-color"
  echo "autostart at boot (optional): systemctl --user enable g2-shirt-color && loginctl enable-linger $USER"
fi
echo "done. Manual start: bash robot/run_robot.sh   (browser: http://<robot-ip>:5001)"
