#!/usr/bin/env bash
# HOST (lab Linux PC). One click / one command: start the Genie Sim container with a window and run
# the G2 Shirt Color demo inside it (sim/demo_around.sh).
#
#   bash sim/lab_start.sh                 # what the desktop icon runs
#   bash sim/lab_start.sh --headless      # no Isaac Sim window
#   bash sim/lab_start.sh --no-pull       # do not update our code from GitHub
#   bash sim/lab_start.sh --container-only   # only start the Genie Sim container, run no demo
#   bash sim/lab_start.sh --demo full --scene basic   # Isaac Sim + YOLO + Llama demo (sim/demo_full.sh)
#   other options are passed on to the demo script (e.g. --dwell 15 --minutes 5)
#
# Genie Sim folder: found automatically (this repo inside it, or the running container's /workspace,
# or ~/geniesim_workspace/genie_sim); override with  GENIE_DIR=/path/to/genie_sim bash sim/lab_start.sh
# Install the desktop icon once with:  bash sim/install_desktop_shortcut.sh

HERE="$(cd "$(dirname "$0")/.." && pwd)"          # .../g2-shirt-color
CONTAINER=${CONTAINER:-geniesim3}
PULL=1; GUI=1; DEMO_ARGS=(); DEMO=demo_around.sh; ONLY_CONTAINER=0
while [ $# -gt 0 ]; do
  case "$1" in
    --no-pull) PULL=0;;
    --container-only) ONLY_CONTAINER=1;;
    --demo) case "$2" in full) DEMO=demo_full.sh;; around) DEMO=demo_around.sh;;
              *) echo "--demo must be full or around"; exit 2;; esac; shift;;
    --headless) GUI=0; DEMO_ARGS+=("$1");;
    -h|--help) sed -n '2,15p' "$0"; exit 0;;
    *) DEMO_ARGS+=("$(printf '%q' "$1")");;
  esac
  shift
done
say()  { echo -e "\033[1;35m[lab]\033[0m $*"; }
fail() { echo -e "\033[1;31m[lab] ERROR:\033[0m $*"; exit 1; }

# ------------------------------------------------------------------ 0. host checks
[ -d /isaac-sim ] && fail "this is the HOST script, but you are inside the container. Run instead:  bash sim/demo_around.sh"
command -v docker >/dev/null || fail "docker not found"
docker info >/dev/null 2>&1 || fail "cannot talk to Docker (is the Docker service running? is your user in the 'docker' group?)"
export PATH="$HOME/.local/bin:$PATH"               # where 'uv tool install' puts the geniesim CLI
GENIESIM=$(command -v geniesim || ls "$HOME"/miniconda3/bin/geniesim "$HOME"/anaconda3/bin/geniesim 2>/dev/null | head -1)
[ -n "$GENIESIM" ] || fail "geniesim CLI not found (open a normal terminal and check: which geniesim)"

# ------------------------------------------------------------------ 1. find the Genie Sim folder
is_genie() { [ -n "$1" ] && [ -d "$1" ] && { [ -f "$1/VERSION" ] || [ -d "$1/source/geniesim_cli" ]; }; }
GENIE="${GENIE_DIR:-}"
if ! is_genie "$GENIE"; then
  for cand in "$(cd "$HERE/../.." 2>/dev/null && pwd)" \
              "$(docker inspect "$CONTAINER" --format '{{range .Mounts}}{{if eq .Destination "/workspace"}}{{.Source}}{{end}}{{end}}' 2>/dev/null)" \
              "$HOME/geniesim_workspace/genie_sim" "$HOME/genie_sim"; do
    is_genie "$cand" && { GENIE="$cand"; break; }
  done
fi
is_genie "$GENIE" || fail "Genie Sim folder not found. Run with:  GENIE_DIR=/path/to/genie_sim bash $0"
say "Genie Sim folder: $GENIE (version $(cat "$GENIE/VERSION" 2>/dev/null || echo ?))"

# ------------------------------------------------------------------ 2. start the container
if [ "$GUI" = 1 ] && [ -n "${DISPLAY:-}" ]; then
  xhost +local: >/dev/null 2>&1 && say "allowed local containers to open windows (xhost +local:)"
fi
RUNNING=$(docker ps --filter "name=^${CONTAINER}$" --format '{{.Names}}')
if [ -n "$RUNNING" ] && [ "$GUI" = 1 ] && [ -z "$(docker exec "$CONTAINER" printenv DISPLAY 2>/dev/null)" ]; then
  say "container $CONTAINER is running WITHOUT a window -> restarting it with a window"
  (cd "$GENIE" && "$GENIESIM" docker5.1 down) || fail "could not stop the container"
  RUNNING=""
fi
if [ -z "$RUNNING" ] && docker ps -a --filter "name=^${CONTAINER}$" --format '{{.Names}}' | grep -qx "$CONTAINER"; then
  # stopped (exited / created / dead) container left from an earlier run or a reboot:
  # 'geniesim docker5.1 up' refuses to start while it exists, so remove it first
  say "container $CONTAINER exists but is stopped ($(docker inspect -f '{{.State.Status}}' "$CONTAINER")) -> removing it (geniesim docker5.1 down)"
  (cd "$GENIE" && "$GENIESIM" docker5.1 down) || docker rm "$CONTAINER" >/dev/null \
    || fail "could not remove the stopped container $CONTAINER (try: docker rm $CONTAINER)"
fi
if [ -z "$RUNNING" ]; then
  say "starting the Genie Sim container (this can take a minute) ..."
  UP_ARGS=(); [ "$GUI" = 0 ] && UP_ARGS=(--headless)
  (cd "$GENIE" && "$GENIESIM" docker5.1 up "${UP_ARGS[@]}") || fail "'geniesim docker5.1 up' failed (see above)"
fi
for i in $(seq 1 60); do
  docker exec "$CONTAINER" test -f /etc/profile.d/geniesim.sh 2>/dev/null && break
  sleep 2
done
docker ps --filter "name=^${CONTAINER}$" --format '{{.Names}}' | grep -qx "$CONTAINER" \
  || fail "container $CONTAINER is not running after start"
say "container $CONTAINER is up"
[ "$ONLY_CONTAINER" = 1 ] && exit 0

# ------------------------------------------------------------------ 3. our code inside the container
if [ "$PULL" = 1 ] && [ -d "$HERE/../.git" ]; then
  say "updating our code from GitHub (git pull) ..."
  if git -C "$HERE/.." pull --ff-only >/tmp/g2sc_pull.log 2>&1; then tail -1 /tmp/g2sc_pull.log
  else say "git pull failed - continuing with the local version"; tail -3 /tmp/g2sc_pull.log; fi
fi
case "$HERE/" in
  "$GENIE"/*) IN_PATH="/workspace/${HERE#"$GENIE"/}";;       # repo already inside the Genie Sim folder
  *) say "copying our code into the container folder ..."
     bash "$HERE/sim/copy_to_container.sh" "$CONTAINER" || fail "copy into the container failed"
     IN_PATH=/workspace/g2sc;;
esac
docker exec "$CONTAINER" test -f "$IN_PATH/sim/$DEMO" \
  || fail "the container does not see $IN_PATH/sim/$DEMO (feature branch checked out / copied?)"

# ------------------------------------------------------------------ 4. run the demo inside
say "starting the demo inside the container (Ctrl+C stops it) ..."
docker exec -it -u "$(id -u):$(id -g)" -e HOME=/home/isaac-sim -w "$IN_PATH" "$CONTAINER" \
    bash -lc "bash sim/$DEMO ${DEMO_ARGS[*]}"
say "demo finished. Results: $GENIE/${IN_PATH#/workspace/}/outputs/ (newest demo_* folder)"
say "the container keeps running; stop it with:  bash $HERE/sim/lab_stop.sh"
