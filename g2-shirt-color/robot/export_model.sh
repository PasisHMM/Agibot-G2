#!/usr/bin/env bash
# Optional speed-up, run ON the robot after install.sh.
#   bash robot/export_model.sh engine   # NVIDIA Jetson: TensorRT FP16 engine (needs the `tensorrt` module)
#   bash robot/export_model.sh onnx     # Basic board / CPU: ONNX (needs onnxruntime to run it)
# Then set MODEL=models/yolov8n-pose.engine (or .onnx) in robot/robot.env.
# The export is tied to this device and IMGSZ; export again after changing IMGSZ.
set -e
HERE="$(cd "$(dirname "$0")/.." && pwd)"; cd "$HERE"
source robot/python.conf
FMT=${1:-engine}
IMGSZ=${IMGSZ:-640}
export YOLO_OFFLINE=1 YOLO_AUTOINSTALL=false YOLO_CONFIG_DIR="$HERE/outputs/.ultralytics"
"$PYTHON" -c "
import sys
from ultralytics import YOLO
fmt, imgsz = '$FMT', int('$IMGSZ')
kw = dict(format=fmt, imgsz=imgsz)
if fmt == 'engine':
    kw.update(half=True, device=0)
print(YOLO('models/yolov8n-pose.pt').export(**kw))
"
