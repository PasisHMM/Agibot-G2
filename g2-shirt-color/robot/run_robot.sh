#!/usr/bin/env bash
# Start G2 Shirt Color on the robot (used manually and by the systemd user service).
HERE="$(cd "$(dirname "$0")/.." && pwd)"
cd "$HERE"
# Robot environment for agibot_gdk. These files belong to AgiBot; we only source them.
[ -f "$HOME/app/env.sh" ] && source "$HOME/app/env.sh"
[ -f "$HOME/app/gdk/scripts/env.sh" ] && source "$HOME/app/gdk/scripts/env.sh"
source robot/python.conf
set -a; source robot/robot.env; set +a
export YOLO_OFFLINE=1 YOLO_AUTOINSTALL=false YOLO_CONFIG_DIR="$HERE/outputs/.ultralytics"
mkdir -p outputs/robot
exec "$PYTHON" g2_app.py --source g2 --mode "$MODE" --every "$EVERY" --tts "$TTS" --asr "$ASR" \
    --imgsz "$IMGSZ" --model "$MODEL" --port "$PORT" --volume "$VOLUME" --save-dir outputs/robot $EXTRA_ARGS
