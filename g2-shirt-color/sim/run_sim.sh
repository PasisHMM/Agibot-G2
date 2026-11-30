#!/usr/bin/env bash
# HOST side (lab computer, Linux). Starts the whole simulation demo:
#   bash sim/run_sim.sh ~/genie_sim [geniesim3-container-name] [seconds]
#
# - copies this g2-shirt-color folder into <genie_sim>/g2sc (the Genie Sim container mounts the repo at
#   /workspace, so it appears as /workspace/g2sc). Only that new folder is written; AgiBot files stay as they are.
# - expects the Genie Sim container to be running: start it before with
#       cd ~/genie_sim && geniesim docker5.1 up --headless        (geniesim3 / Isaac Sim 5.1)
# - runs sim/in_container.sh inside it as your user (same as `geniesim docker5.1 into`).
set -e
GENIE=${1:?usage: bash sim/run_sim.sh <genie_sim repo path> [container] [seconds]}
CONTAINER=${2:-geniesim3}
SECS=${3:-90}
HERE="$(cd "$(dirname "$0")/.." && pwd)"
GENIE="$(cd "$GENIE" && pwd)"

docker ps --format '{{.Names}}' | grep -qx "$CONTAINER" || {
  echo "container $CONTAINER is not running. Start it:  cd $GENIE && geniesim docker5.1 up --headless"; exit 1; }

echo "[host] genie_sim version: $(cat "$GENIE/VERSION" 2>/dev/null || echo unknown)"
echo "[host] syncing $HERE -> $GENIE/g2sc"
mkdir -p "$GENIE/g2sc"
if command -v rsync >/dev/null; then
  rsync -a --delete --exclude .venv --exclude .venv-sim --exclude outputs --exclude data --exclude .git \
        "$HERE/" "$GENIE/g2sc/"
else  # no rsync: plain copy of the code folders/files (keeps an existing .venv-sim and outputs)
  (cd "$HERE" && tar cf - --exclude .venv --exclude .venv-sim --exclude outputs --exclude data --exclude .git .) \
    | (cd "$GENIE/g2sc" && tar xf -)
fi
mkdir -p "$GENIE/g2sc/outputs"

docker exec -it -u "$(id -u):$(id -g)" -e HOME=/home/isaac-sim -e SIM_ARGS="${SIM_ARGS:-}" \
    -w /workspace/g2sc "$CONTAINER" bash -lc "bash sim/in_container.sh $SECS"

echo "[host] results: $GENIE/g2sc/outputs/sim_run  and  $GENIE/g2sc/outputs/sim_frames"
