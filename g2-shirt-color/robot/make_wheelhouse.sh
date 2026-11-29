#!/usr/bin/env bash
# Run on a PC WITH internet (Linux, macOS or Git Bash on Windows; needs `pip` or `uvx`).
# Downloads the small extra wheels the robot needs for OUR venv, for linux aarch64.
# torch / torchvision / opencv / numpy are NOT downloaded: on the robot they come from the grasp demo's
# own wheelhouse (same pinned versions), so nothing large has to be copied.
#   bash robot/make_wheelhouse.sh [PYTHON_VERSION]     # default 3.12; use the version check_robot.py reported
set -e
PYV=${1:-3.12}
DEST="$(cd "$(dirname "$0")" && pwd)/wheelhouse"
mkdir -p "$DEST"
PIP="pip"
command -v pip >/dev/null 2>&1 || PIP="uvx --from pip==25.3 pip"
$PIP download --only-binary=:all: --no-deps -d "$DEST" \
    --platform manylinux_2_28_aarch64 --platform manylinux2014_aarch64 --python-version "$PYV" \
    ultralytics==8.4.145 lap==0.5.14 pyyaml==6.0.4
# Optional for the CPU/ONNX path (Basic board), if check_robot.py shows no CUDA:
# $PIP download --only-binary=:all: --no-deps -d "$DEST" --platform manylinux_2_28_aarch64 \
#     --python-version "$PYV" onnxruntime
ls -la "$DEST"
