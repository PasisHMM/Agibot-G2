#!/usr/bin/env bash
# AGIBOT G2 with two OmniHand Pro 2025 hands in Isaac Sim 5.1 - SIMULATION ONLY. Independent of demo_gestures.sh,
# gesture_app.py and g2-shirt-color (no YOLO / Llama / Ollama / ROS 2 / GDK).
#
#   bash g2-gestures/demo_robot_omnihand.sh --check            # assets + assembly checks, reports, no motion
#   bash g2-gestures/demo_robot_omnihand.sh                    # assemble + physics + control panel (GUI)
#   bash g2-gestures/demo_robot_omnihand.sh --assemble-only    # assemble and show, no physics (mount calibration)
#   bash g2-gestures/demo_robot_omnihand.sh --gesture peace [--side right|left|both]
#   bash g2-gestures/demo_robot_omnihand.sh --gesture arm_wave
#   bash g2-gestures/demo_robot_omnihand.sh --robot-asset R.usd --left-hand-asset L.usd --right-hand-asset R2.usd
#   bash g2-gestures/demo_robot_omnihand.sh --complete-asset G2_with_omnihand.usd
# Options: --config FILE (default configs/robot_omnihand.json)  --articulation single|multi  --search-dir DIR (repeat)
#          --no-discovery  --speed 0.4  --headless  --no-ui  --exit-after S  --container NAME (default geniesim3)
# HOST: starts the Genie Sim container if it is not running (geniesim CLI, like g2-shirt-color/sim/lab_start.sh),
# never restarts a running one, copies g2-gestures into it, runs the app inside, leaves the container running.

cd "$(dirname "$0")" || exit 1
HERE=$(pwd)
ARGS=("$@")
CONTAINER=${CONTAINER:-geniesim3}
APPARGS=(); CHECK=0; HEADLESS=0
need() { [ $# -ge 2 ] && [ -n "$2" ] || { echo "option $1 needs a value"; exit 2; }; }
while [ $# -gt 0 ]; do
  case "$1" in
    --check) CHECK=1; APPARGS+=(--check); shift;;
    --assemble-only|--no-ui|--no-discovery) APPARGS+=("$1"); shift;;
    --headless) HEADLESS=1; APPARGS+=(--headless); shift;;
    --gesture) need "$@"; [[ "$2" =~ ^[A-Za-z0-9_-]+$ ]] || { echo "bad --gesture name"; exit 2; }; APPARGS+=(--gesture "$2"); shift 2;;
    --side) need "$@"; case "$2" in right|left|both) ;; *) echo "--side must be right|left|both"; exit 2;; esac; APPARGS+=(--side "$2"); shift 2;;
    --articulation) need "$@"; case "$2" in single|multi) ;; *) echo "--articulation must be single|multi"; exit 2;; esac; APPARGS+=(--articulation "$2"); shift 2;;
    --robot-asset|--left-hand-asset|--right-hand-asset|--complete-asset|--config) need "$@"; APPARGS+=("$1" "$2"); shift 2;;
    --search-dir) need "$@"; SEARCH+=("$2"); shift 2;;
    --speed|--exit-after) need "$@"; [[ "$2" =~ ^[0-9.]+$ ]] || { echo "$1 needs a number"; exit 2; }; APPARGS+=("$1" "$2"); shift 2;;
    --container) need "$@"; CONTAINER="$2"; shift 2;;
    -h|--help) sed -n '2,17p' "$0"; exit 0;;
    *) echo "unknown option: $1 (see --help)"; exit 2;;
  esac
done
[ ${#SEARCH[@]} -gt 0 ] && APPARGS+=(--search "${SEARCH[@]}")

say()  { echo -e "\033[1;34m[g2-omnihand]\033[0m $*"; }
ok()   { echo -e "\033[1;32m[g2-omnihand] OK\033[0m $*"; }
warn() { echo -e "\033[1;33m[g2-omnihand] WARNING:\033[0m $*"; }
fail() { echo -e "\033[1;31m[g2-omnihand] ERROR:\033[0m $*"; exit 1; }

# ------------------------------------------------------------------ HOST
if [ ! -d /isaac-sim ]; then
  command -v docker >/dev/null || fail "docker not found"
  docker info >/dev/null 2>&1 || fail "cannot talk to Docker (service running? user in the docker group?)"
  export PATH="$HOME/.local/bin:$PATH"
  GENIESIM=$(command -v geniesim || ls "$HOME"/miniconda3/bin/geniesim "$HOME"/anaconda3/bin/geniesim 2>/dev/null | head -1)
  is_genie() { [ -n "$1" ] && [ -d "$1" ] && { [ -f "$1/VERSION" ] || [ -d "$1/source/geniesim_cli" ]; }; }
  GENIE="${GENIE_DIR:-}"
  if ! is_genie "$GENIE"; then
    for cand in "$(cd "$HERE/../.." 2>/dev/null && pwd)" \
                "$(docker inspect "$CONTAINER" --format '{{range .Mounts}}{{if eq .Destination "/workspace"}}{{.Source}}{{end}}{{end}}' 2>/dev/null)" \
                "$HOME/geniesim_workspace/genie_sim" "$HOME/genie_sim"; do
      is_genie "$cand" && { GENIE="$cand"; break; }
    done
  fi
  RUNNING=$(docker ps --filter "name=^${CONTAINER}$" --format '{{.Names}}')
  if [ -z "$RUNNING" ]; then
    [ -n "$GENIESIM" ] || fail "container $CONTAINER is not running and the geniesim CLI was not found (which geniesim)"
    is_genie "$GENIE" || fail "Genie Sim folder not found; run with  GENIE_DIR=/path/to/genie_sim bash $0 ..."
    [ -n "${DISPLAY:-}" ] && xhost +local: >/dev/null 2>&1
    UP=(); [ "$HEADLESS" = 1 ] && UP=(--headless)
    say "starting the Genie Sim container ($GENIE: geniesim docker5.1 up ${UP[*]}) ..."
    (cd "$GENIE" && "$GENIESIM" docker5.1 up "${UP[@]}") || fail "'geniesim docker5.1 up' failed (see above)"
    for i in $(seq 1 60); do docker exec "$CONTAINER" test -f /etc/profile.d/geniesim.sh 2>/dev/null && break; sleep 2; done
  else
    say "reusing the running container $CONTAINER (it is never restarted by this script)"
    if [ "$HEADLESS" = 0 ] && [ -z "$(docker exec "$CONTAINER" printenv DISPLAY 2>/dev/null)" ]; then
      warn "the running container has no DISPLAY: Isaac Sim will run HEADLESS. For the GUI, stop it yourself when nothing
         else uses it (bash g2-shirt-color/sim/lab_stop.sh) and rerun this command."
      APPARGS+=(--headless)
    fi
  fi
  docker ps --filter "name=^${CONTAINER}$" --format '{{.Names}}' | grep -qx "$CONTAINER" || fail "container $CONTAINER not running"
  OTHERS=$(docker exec "$CONTAINER" pgrep -af "omni_python|isaac-sim/kit|python.sh" 2>/dev/null | grep -v pgrep | head -3)
  [ -n "$OTHERS" ] && warn "another Isaac Sim process is running in $CONTAINER (it is NOT stopped; GPU memory may not suffice):
$OTHERS"
  GENIE_MNT=$(docker inspect "$CONTAINER" --format '{{range .Mounts}}{{if eq .Destination "/workspace"}}{{.Source}}{{end}}{{end}}')
  [ -n "$GENIE_MNT" ] && [ -d "$GENIE_MNT" ] || fail "cannot find the folder mounted at /workspace in $CONTAINER"
  case "$HERE/" in
    "$GENIE_MNT"/*) IN="/workspace/${HERE#"$GENIE_MNT"/}";;
    *) mkdir -p "$GENIE_MNT/g2gestures" || fail "cannot write $GENIE_MNT/g2gestures"
       if command -v rsync >/dev/null; then rsync -a --exclude outputs --exclude gestures/custom "$HERE/" "$GENIE_MNT/g2gestures/"
       else (cd "$HERE" && tar cf - --exclude ./outputs --exclude ./gestures/custom .) | (cd "$GENIE_MNT/g2gestures" && tar xf -); fi
       IN=/workspace/g2gestures; say "project copied to $GENIE_MNT/g2gestures (container: $IN)";;
  esac
  # host asset paths outside the mount: copy the asset folder (URDF: the whole description folder) into the mount
  NEW=(); i=0
  while [ $i -lt ${#APPARGS[@]} ]; do
    a=${APPARGS[$i]}
    case "$a" in
      --robot-asset|--left-hand-asset|--right-hand-asset|--complete-asset|--config)
        src=${APPARGS[$((i + 1))]}; i=$((i + 2))
        case "$src" in
          /geniesim_assets/*|/workspace/*) NEW+=("$a" "$src"); continue;;
        esac
        [ -e "$src" ] || fail "$a: not found on the host: $src"
        src=$(cd "$(dirname "$src")" && pwd)/$(basename "$src")
        case "$src" in "$GENIE_MNT"/*) NEW+=("$a" "/workspace/${src#"$GENIE_MNT"/}"); continue;; esac
        if [[ "$src" == *.urdf ]]; then d=$(dirname "$(dirname "$src")"); rel="$(basename "$d")/$(basename "$(dirname "$src")")/$(basename "$src")"
        else d=$(dirname "$src"); rel="$(basename "$d")/$(basename "$src")"; fi
        mkdir -p "$GENIE_MNT/g2gestures/assets" && cp -r "$d" "$GENIE_MNT/g2gestures/assets/" || fail "copy of $d failed"
        NEW+=("$a" "/workspace/g2gestures/assets/$rel");;
      *) NEW+=("$a"); i=$((i + 1));;
    esac
  done
  Q=$(printf '%q ' "${NEW[@]}")
  say "running inside $CONTAINER: bash demo_robot_omnihand.sh $Q"
  docker exec -it -u "$(id -u):$(id -g)" -e HOME=/home/isaac-sim -w "$IN" "$CONTAINER" bash -lc "bash demo_robot_omnihand.sh $Q"
  RC=$?
  say "finished (exit $RC). The container $CONTAINER keeps running. Results: <Genie Sim folder>/g2gestures/outputs/"
  exit $RC
fi

# ------------------------------------------------------------------ CONTAINER
command -v omni_python >/dev/null || fail "omni_python not found: not the Genie Sim container?"
for f in robot_omnihand_app.py gestures_core/assembly.py gestures_core/assets.py configs/robot_omnihand.json; do
  [ -f "$f" ] || fail "missing $HERE/$f"
done
OUT="outputs/robot_omnihand_$(date +%Y%m%d_%H%M%S)"
mkdir -p "$OUT" || fail "cannot write $HERE/outputs"
printf '%q ' "$0" "${ARGS[@]}" > "$OUT/command.txt"; echo >> "$OUT/command.txt"
command -v nvidia-smi >/dev/null && ok "GPU: $(nvidia-smi --query-gpu=name,memory.used,memory.total --format=csv,noheader | head -1)"
pgrep -f "spawn_people_publish.py|gesture_app.py|robot_omnihand_app.py" >/dev/null && \
  warn "another of our Isaac Sim scripts is running (not stopped). Two Isaac Sim instances may not fit in GPU memory."
say "asset discovery (file names only; the app inspects the chosen files):"
python3 - "${SEARCH[@]}" <<'PY' | tee "$OUT/discovery.txt"
import json, sys
sys.path.insert(0, ".")
from gestures_core.assets import discover, pick
f = discover(sys.argv[1:] or None)
print("   searched:", f["dirs"])
print("   complete G2+OmniHand:", [x["path"] for x in f["complete"]] or "none")
for s in ("left", "right", "unknown_side"):
    print(f"   OmniHand Pro {s}:", [x["path"] for x in f["hand"][s]] or "none")
print("   G2 robot:", [x["path"] for x in f["robot"]][:5] or "none")
if f["other_hand"]:
    print("   ignored non-Pro OmniHand files:", len(f["other_hand"]))
PY
LIB=$(find /isaac-sim /usr/local/lib /usr/lib -name 'libgfortran-040039e1.so*' 2>/dev/null | head -1)
[ -n "$LIB" ] && export LD_LIBRARY_PATH="$(dirname "$LIB")${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
[ -z "${DISPLAY:-}" ] && [[ " ${APPARGS[*]} " != *" --headless "* ]] && { warn "no DISPLAY: headless"; APPARGS+=(--headless); }
say "starting Isaac Sim (first start can take minutes). Commands from a second container shell:"
say "   cd $HERE && G2G_PORT=47121 python3 gesture_cli.py state | play peace right | combo combo_wave_open | verify"
omni_python robot_omnihand_app.py --out "$OUT" --kit-dir /workspace/.kit "${APPARGS[@]}" 2>&1 | tee "$OUT/console.log"
RC=${PIPESTATUS[0]}
case "$RC" in
  0) ok "finished. Results: $HERE/$OUT";;
  2) warn "assets missing (see above / $OUT/assets.json). The standalone demos still work: bash demo_gestures.sh --hand right";;
  *) warn "exit $RC. Full log: $HERE/$OUT/console.log and app.log";;
esac
exit $RC
