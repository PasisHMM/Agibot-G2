#!/usr/bin/env bash
# HOST side (lab computer, Linux). Starts the whole simulation demo:
#   bash sim/run_sim.sh [container] [seconds]          (defaults: geniesim3, 90)
#
# - copies this g2-shirt-color folder into the folder the container mounts at /workspace
#   (found automatically, see sim/copy_to_container.sh), visible inside as /workspace/g2sc
# - expects the Genie Sim container to be running: start it before, in your Genie Sim folder, with
#       geniesim docker5.1 up --headless        (geniesim3 / Isaac Sim 5.1)
# - runs sim/in_container.sh inside it as your user (same as `geniesim docker5.1 into`).
# Old form `bash sim/run_sim.sh <genie_sim path> [container] [seconds]` still works (the path is ignored).
set -e
[ -n "$1" ] && [ -d "$1" ] && shift   # old form: first argument was the Genie Sim path
CONTAINER=${1:-geniesim3}
SECS=${2:-90}
HERE="$(cd "$(dirname "$0")/.." && pwd)"

bash "$HERE/sim/copy_to_container.sh" "$CONTAINER"
GENIE=$(cat "$HERE/sim/.genie_path")

docker exec -it -u "$(id -u):$(id -g)" -e HOME=/home/isaac-sim -e SIM_ARGS="${SIM_ARGS:-}" \
    -w /workspace/g2sc "$CONTAINER" bash -lc "bash sim/in_container.sh $SECS"

echo "[host] results: $GENIE/g2sc/outputs/sim_run  and  $GENIE/g2sc/outputs/sim_frames"
