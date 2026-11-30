#!/usr/bin/env bash
# INSIDE the Genie Sim container: one-time Python environment for our node / analysis (.venv-sim in our
# folder). Uses the container's python3 (3.12 + ROS 2 Jazzy) with --system-site-packages, so rclpy and
# the container's torch stay visible. Needs internet the first time. AgiBot's files are not changed.
#   bash sim/setup_venv.sh
set -e
cd "$(dirname "$0")/.."
if [ ! -x .venv-sim/bin/python ]; then
  echo "[setup_venv] creating .venv-sim (one time, a few minutes)"
  # without the python3-venv package, ensurepip is missing: then create it without pip and use the
  # system pip (visible through --system-site-packages); it still installs into .venv-sim
  python3 -m venv --system-site-packages .venv-sim 2>/dev/null || {
    rm -rf .venv-sim; python3 -m venv --system-site-packages --without-pip .venv-sim; }
  .venv-sim/bin/python -m pip --version >/dev/null || { echo "no pip available in the container"; exit 1; }
  .venv-sim/bin/python -c "import torch" 2>/dev/null || \
    .venv-sim/bin/python -m pip install -q torch==2.14.0 torchvision==0.29.0 --index-url https://download.pytorch.org/whl/cu130
  .venv-sim/bin/python -m pip install -q ultralytics==8.4.145 lap==0.5.14 pyyaml numpy==2.5.3 opencv-python==5.0.0.93
fi
[ -f models/yolov8n-pose.pt ] || .venv-sim/bin/python scripts/download_models.py
.venv-sim/bin/python -c "import torch, ultralytics, cv2, numpy; print('[setup_venv] ok: torch', torch.__version__, 'cuda', torch.cuda.is_available(), '| ultralytics', ultralytics.__version__)"
