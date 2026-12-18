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
OUT=$(mktemp)
set +e
python3 -u robot_play.py arm_wave 2>&1 | tee "$OUT"
rc=${PIPESTATUS[0]}
set -e
if [ "$rc" != 0 ] && grep -q "mc_impl_config.json: response timeout" "$OUT"; then
  cat >&2 <<'EOF'
lab_wave: the robot did not answer the GDK's motion-config request; the arm did not move.
  Usual cause: the robot's software was updated and the GDK on this PC is older (2026-12-18: robot 4.2.5, PC 4.1.5).
  Fix: reinstall the GDK from the robot (the lab script's step P5.2 now does this when the robot's GDK changed):
    curl -fsSL http://10.42.1.101:8849/install.sh | bash
  Also check the robot's GDK mode: ~/.cache/agibot/app/bin/mode_switch prints "current mode"; it must not be idle
  (switch with: mode_switch --mode base, only with the team member's OK).
EOF
fi
rm -f "$OUT"
exit "$rc"
