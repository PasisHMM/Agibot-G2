#!/usr/bin/env bash
# ONE wave on the REAL G2 for the greeting hook (g2_app.py --gesture command). MOVES THE RIGHT ARM.
#
# Source: g2-gestures/robot_play.py + gestures/robot/arm_wave.json, run safely on the real G2 on 2026-12-16
# (lab PC, right arm, team member at the E-stop). Joint values are unchanged; this script only calls it once.
# robot_play.py: contact collision detection on, every keyframe a planned move_arm_joint (self-collision
# checked), then back to the start pose. It has its own gdk_init/gdk_release, so it runs as a SEPARATE
# process (command backend), never inside g2_app.py (lab plan Part E2).
#
# Use (inside g2dev, in g2-shirt-color, after `source ~/.cache/agibot/app/env.sh`), only with a person at the
# E-stop, nobody within reach of the arms, and the team member's go:
#   bash robot/lab_wave.sh                     # one wave alone (lab plan E3 step 2)
#   python3 g2_app.py --source g2 --tts print --asr none --dialogue llama \
#     --gesture command --gesture-cmd "bash robot/lab_wave.sh" --gesture-confirm-estop
# Exit code 0 = wave done and arm back at the start pose; not 0 = a keyframe was rejected or an error.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
GESTURES="$(cd "$HERE/../../g2-gestures" && pwd)"
[ -f "$GESTURES/robot_play.py" ] || { echo "lab_wave: $GESTURES/robot_play.py not found" >&2; exit 2; }

# The GDK's python needs the system libexpat on this PC (XML_SetHashSalt16Bytes error otherwise).
EXPAT=/usr/lib/x86_64-linux-gnu/libexpat.so.1
if [ -f "$EXPAT" ]; then export LD_PRELOAD="$EXPAT${LD_PRELOAD:+:$LD_PRELOAD}"; fi

cd "$GESTURES"
exec python3 -u robot_play.py arm_wave
