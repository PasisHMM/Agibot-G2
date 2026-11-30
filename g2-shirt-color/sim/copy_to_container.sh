#!/usr/bin/env bash
# HOST side. Copies this g2-shirt-color folder into the folder that the running Genie Sim container
# mounts at /workspace, as <that folder>/g2sc  ->  visible in the container as /workspace/g2sc.
# The folder is found with `docker inspect` (no need to know where Genie Sim is installed).
#   bash sim/copy_to_container.sh [container]        (default container: geniesim3)
# Prints the host folder at the end (also written to sim/.genie_path for run_sim.sh).
# Only the new g2sc folder is written; AgiBot files are not changed. .venv-sim and outputs are kept.
set -e
CONTAINER=${1:-geniesim3}
HERE="$(cd "$(dirname "$0")/.." && pwd)"

docker ps --format '{{.Names}}' | grep -qx "$CONTAINER" || {
  echo "container '$CONTAINER' is not running."
  echo "running containers: $(docker ps --format '{{.Names}}' | tr '\n' ' ')"
  echo "start it in your Genie Sim folder with:  geniesim docker5.1 up --headless"; exit 1; }

GENIE=$(docker inspect "$CONTAINER" \
  --format '{{range .Mounts}}{{if eq .Destination "/workspace"}}{{.Source}}{{end}}{{end}}')
if [ -z "$GENIE" ] || [ ! -d "$GENIE" ]; then
  echo "could not find the host folder mounted at /workspace in '$CONTAINER'. Mounts:"
  docker inspect "$CONTAINER" --format '{{range .Mounts}}  {{.Source}} -> {{.Destination}}{{println}}{{end}}'
  exit 1
fi
echo "[host] container $CONTAINER mounts $GENIE at /workspace"
echo "[host] genie_sim version: $(cat "$GENIE/VERSION" 2>/dev/null || echo unknown)"

mkdir -p "$GENIE/g2sc/outputs"
if command -v rsync >/dev/null; then
  rsync -a --exclude .venv --exclude .venv-sim --exclude outputs --exclude data --exclude .git \
        "$HERE/" "$GENIE/g2sc/"
else
  (cd "$HERE" && tar cf - --exclude .venv --exclude .venv-sim --exclude outputs --exclude data --exclude .git .) \
    | (cd "$GENIE/g2sc" && tar xf -)
fi
[ -d "$HERE/data" ] && cp -r "$HERE/data" "$GENIE/g2sc/" 2>/dev/null || true   # billboard photos, if any
echo "$GENIE" > "$HERE/sim/.genie_path"

if docker exec "$CONTAINER" test -f /workspace/g2sc/sim/spawn_people_publish.py; then
  echo "[host] OK: /workspace/g2sc is visible inside the container"
else
  echo "[host] ERROR: copied to $GENIE/g2sc but the container does not see /workspace/g2sc"; exit 1
fi
echo "[host] results will appear in: $GENIE/g2sc/outputs"
