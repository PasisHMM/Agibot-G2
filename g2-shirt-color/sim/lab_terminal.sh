#!/usr/bin/env bash
# Used by the desktop icons: runs sim/lab_start.sh or sim/lab_stop.sh in the opened terminal window and
# keeps the window open at the end so the messages can be read.
#   bash -i sim/lab_terminal.sh start|stop
HERE="$(cd "$(dirname "$0")" && pwd)"
case "${1:-start}" in
  stop) bash "$HERE/lab_stop.sh" ;;
  *)    bash "$HERE/lab_start.sh" ;;
esac
echo
read -r -p "Press Enter to close this window " _
