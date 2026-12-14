#!/usr/bin/env bash
# OmniHand Pro 2025 / AGIBOT G2 gesture demo in Isaac Sim 5.1 - SIMULATION ONLY, independent of g2-shirt-color.
#
#   bash g2-gestures/demo_gestures.sh --check                 # environment + asset inspection, nothing started
#   bash g2-gestures/demo_gestures.sh --hand right            # hand-only mode (default)
#   bash g2-gestures/demo_gestures.sh --hand left
#   bash g2-gestures/demo_gestures.sh --gesture peace         # play one gesture after start
#   bash g2-gestures/demo_gestures.sh --asset /path/to/asset.usd|.urdf
#   bash g2-gestures/demo_gestures.sh --mode robot            # G2 robot (default asset: Genie Sim G2 USD)
#   bash g2-gestures/demo_gestures.sh --joint-test            # automated joint test after start
#   bash g2-gestures/demo_gestures.sh --get-assets            # git clone the official OmniHand Pro description (internet)
# More: --headless  --no-ui  --speed 0.3  --passive auto|coupled|ignore  --no-gravity  --exit-after S
#       --container geniesim3 (host only)
# Works on the HOST (runs itself inside the running Genie Sim container) or inside the container.
# Never stops other processes, never touches the perception demo, GDK or Python environments.

cd "$(dirname "$0")" || exit 1
HERE=$(pwd)
ARGS=("$@")
MODE=hand; HAND=right; ASSET=""; GESTURE=""; CHECK=0; JTEST=0; HEADLESS=0; NOUI=0; SPEED=""; PASSIVE=""
NOGRAV=0; EXIT_AFTER=""; GET=0; CONTAINER=${CONTAINER:-geniesim3}
need() { [ $# -ge 2 ] && [ -n "$2" ] || { echo "option $1 needs a value"; exit 2; }; }
while [ $# -gt 0 ]; do
  case "$1" in
    --mode) need "$@"; MODE="$2"; shift 2;;
    --hand) need "$@"; HAND="$2"; shift 2;;
    --asset) need "$@"; ASSET="$2"; shift 2;;
    --gesture) need "$@"; GESTURE="$2"; shift 2;;
    --speed) need "$@"; SPEED="$2"; shift 2;;
    --passive) need "$@"; PASSIVE="$2"; shift 2;;
    --exit-after) need "$@"; EXIT_AFTER="$2"; shift 2;;
    --container) need "$@"; CONTAINER="$2"; shift 2;;
    --check) CHECK=1; shift;;
    --joint-test) JTEST=1; shift;;
    --headless) HEADLESS=1; shift;;
    --no-ui) NOUI=1; shift;;
    --no-gravity) NOGRAV=1; shift;;
    --get-assets) GET=1; shift;;
    -h|--help) sed -n '2,17p' "$0"; exit 0;;
    *) echo "unknown option: $1 (see --help)"; exit 2;;
  esac
done
case "$MODE" in hand|robot) ;; *) echo "--mode must be hand or robot"; exit 2;; esac
case "$HAND" in right|left) ;; *) echo "--hand must be right or left"; exit 2;; esac
case "$PASSIVE" in ""|auto|coupled|ignore) ;; *) echo "--passive must be auto|coupled|ignore"; exit 2;; esac
[[ -z "$GESTURE" || "$GESTURE" =~ ^[A-Za-z0-9_-]+$ ]] || { echo "bad --gesture name"; exit 2; }

say()  { echo -e "\033[1;35m[gestures]\033[0m $*"; }
ok()   { echo -e "\033[1;32m[gestures] OK\033[0m $*"; }
warn() { echo -e "\033[1;33m[gestures] WARNING:\033[0m $*"; }
fail() { echo -e "\033[1;31m[gestures] ERROR:\033[0m $*"; exit 1; }
DESC_REPO=https://github.com/AgibotTech/agilink_omnihand_pro_description.git

if [ "$GET" = 1 ]; then
  mkdir -p "$HERE/assets"
  if [ -d "$HERE/assets/agilink_omnihand_pro_description/.git" ]; then
    say "official description already present: $HERE/assets/agilink_omnihand_pro_description (git pull to update)"
  else
    git clone --depth 1 "$DESC_REPO" "$HERE/assets/agilink_omnihand_pro_description" || fail "git clone failed (internet?)"
  fi
  ok "URDFs: $HERE/assets/agilink_omnihand_pro_description/urdf/omnihand_pro_{right,left}.urdf"
  [ $# -eq 0 ] && [ "${#ARGS[@]}" -eq 1 ] && exit 0
fi

# ------------------------------------------------------------------ HOST: run inside the container
if [ ! -d /isaac-sim ]; then
  command -v docker >/dev/null || fail "docker not found (run this on the lab PC or inside the Genie Sim container)"
  if ! docker ps --format '{{.Names}}' | grep -qx "$CONTAINER"; then
    # start the Genie Sim container (removes a stopped one first) with the shared lab helper
    START="$HERE/../g2-shirt-color/sim/lab_start.sh"
    [ -f "$START" ] || fail "container $CONTAINER is not running.
       Start it in your Genie Sim folder:  geniesim docker5.1 up      (with a window), then rerun this command."
    say "container $CONTAINER is not running -> starting it"
    SA=(--no-pull --container-only); [ "$HEADLESS" = 1 ] && SA+=(--headless)
    CONTAINER="$CONTAINER" bash "$START" "${SA[@]}" || fail "could not start the container $CONTAINER"
  fi
  GENIE=$(docker inspect "$CONTAINER" --format '{{range .Mounts}}{{if eq .Destination "/workspace"}}{{.Source}}{{end}}{{end}}')
  [ -n "$GENIE" ] && [ -d "$GENIE" ] || fail "cannot find the host folder mounted at /workspace in $CONTAINER"
  case "$HERE/" in
    "$GENIE"/*) IN="/workspace/${HERE#"$GENIE"/}";;
    *) mkdir -p "$GENIE/g2gestures" || fail "cannot write $GENIE/g2gestures"
       if command -v rsync >/dev/null; then rsync -a --exclude outputs --exclude gestures/custom "$HERE/" "$GENIE/g2gestures/"
       else (cd "$HERE" && tar cf - --exclude ./outputs --exclude ./gestures/custom .) | (cd "$GENIE/g2gestures" && tar xf -); fi
       IN=/workspace/g2gestures; say "copied g2-gestures to $GENIE/g2gestures (container: $IN)";;
  esac
  NEWARGS=()
  i=0
  while [ $i -lt ${#ARGS[@]} ]; do
    a=${ARGS[$i]}
    if [ "$a" = "--asset" ]; then
      src=${ARGS[$((i + 1))]}; i=$((i + 2))
      [ -e "$src" ] || fail "asset not found on the host: $src"
      src=$(cd "$(dirname "$src")" && pwd)/$(basename "$src")
      case "$src" in
        "$GENIE"/*) NEWARGS+=(--asset "/workspace/${src#"$GENIE"/}");;
        /geniesim_assets/*) NEWARGS+=(--asset "$src");;
        *) if [[ "$src" == *.urdf ]]; then srcdir=$(dirname "$(dirname "$src")"); rel="$(basename "$srcdir")/$(basename "$(dirname "$src")")/$(basename "$src")"
           else srcdir=$(dirname "$src"); rel="$(basename "$srcdir")/$(basename "$src")"; fi
           mkdir -p "$GENIE/g2gestures/assets" && cp -r "$srcdir" "$GENIE/g2gestures/assets/" \
             || fail "could not copy $srcdir into the container folder"
           say "copied asset folder $srcdir -> $GENIE/g2gestures/assets/"
           NEWARGS+=(--asset "/workspace/g2gestures/assets/$rel");;
      esac
      continue
    fi
    NEWARGS+=("$a"); i=$((i + 1))
  done
  [ -n "${DISPLAY:-}" ] && xhost +local: >/dev/null 2>&1
  QUOTED=$(printf '%q ' "${NEWARGS[@]}")
  say "running inside $CONTAINER: bash demo_gestures.sh $QUOTED"
  exec docker exec -it -u "$(id -u):$(id -g)" -e HOME=/home/isaac-sim -w "$IN" "$CONTAINER" \
       bash -lc "bash demo_gestures.sh $QUOTED"
fi

# ------------------------------------------------------------------ CONTAINER
command -v omni_python >/dev/null || fail "omni_python not found: not the Genie Sim container?"
for f in gesture_app.py inspect_joints.py gesture_cli.py gestures_core/controller.py models/omnihand_pro_2025.json; do
  [ -f "$f" ] || fail "missing $HERE/$f"
done
OUT="outputs/run_$(date +%Y%m%d_%H%M%S)"
mkdir -p "$OUT" || fail "cannot write $HERE/outputs"
printf '%q ' "$0" "${ARGS[@]}" > "$OUT/command.txt"; echo >> "$OUT/command.txt"
command -v nvidia-smi >/dev/null && ok "GPU: $(nvidia-smi --query-gpu=name,memory.used,memory.total --format=csv,noheader | head -1)"
pgrep -f spawn_people_publish.py >/dev/null && warn "the perception simulation (spawn_people_publish.py) is running. Two Isaac Sim instances may not fit in GPU memory; it is NOT stopped. Recommended: stop it first (Ctrl+C in its terminal)."
pgrep -f gesture_app.py >/dev/null && warn "another gesture_app.py is running (UDP port 47120 will be busy for this one)"

# ---- asset discovery (explicit > assets/ folder > search); never guessed
if [ -z "$ASSET" ]; then
  if [ "$MODE" = robot ]; then
    [ -f /geniesim_assets/robot/G2_omnipicker/robot_fix.usda ] && ASSET=/geniesim_assets/robot/G2_omnipicker/robot_fix.usda
  else
    for c in "assets/agilink_omnihand_pro_description/urdf/omnihand_pro_${HAND}.urdf"; do [ -f "$c" ] && ASSET=$c && break; done
    if [ -z "$ASSET" ]; then
      ASSET=$(python3 inspect_joints.py --search /geniesim_assets /workspace --out "$OUT/search.json" 2>/dev/null \
              | grep -iE "omnihand_pro.*${HAND}.*\.(usd|usda|usdc)$" | head -1 | sed 's/^ *//')
      [ -z "$ASSET" ] && ASSET=$(python3 -c "import json;f=json.load(open('$OUT/search.json'))['search']['found'];print(next((x for x in f if 'omnihand_pro' in x.lower() and '$HAND' in x.lower() and x.lower().endswith('.urdf')),''))" 2>/dev/null)
    fi
  fi
fi
if [ -z "$ASSET" ]; then
  fail "no $MODE asset found. Options:
       bash demo_gestures.sh --get-assets        (official OmniHand Pro 2025 URDF from GitHub, needs internet)
       bash demo_gestures.sh --asset /path/to/omnihand_pro_${HAND}.usd   (an asset you already have)
       python3 inspect_joints.py --search /geniesim_assets /workspace ~/   (list candidates)"
fi
[ -e "$ASSET" ] || fail "asset not found: $ASSET"
if [[ "$ASSET" == *.urdf ]] && grep -q "package://" "$ASSET"; then
  RES="$OUT/$(basename "${ASSET%.urdf}")_resolved.urdf"
  N=$(python3 -c "import sys; sys.path.insert(0,'.'); from gestures_core.urdf import resolve_package_uris as r; print(r(sys.argv[1], sys.argv[2]))" "$ASSET" "$RES") \
    || fail "could not resolve package:// paths in $ASSET"
  say "URDF mesh paths resolved ($N package:// URIs) -> $RES"
  ASSET=$RES
fi
ok "asset: $ASSET"

if [[ "$ASSET" == *.urdf ]]; then
  python3 inspect_joints.py --asset "$ASSET" --out "$OUT/inspect.json" | sed 's/^/       /'
fi
if [ "$CHECK" = 1 ]; then
  if [[ "$ASSET" != *.urdf ]]; then
    say "inspecting the USD with Isaac Sim's Python (headless, ~1 min) ..."
    LIB=$(find /isaac-sim /usr/local/lib /usr/lib -name 'libgfortran-040039e1.so*' 2>/dev/null | head -1)
    [ -n "$LIB" ] && export LD_LIBRARY_PATH="$(dirname "$LIB")${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
    timeout 600 omni_python inspect_joints.py --asset "$ASSET" --out "$OUT/inspect.json" 2>&1 | grep -E "finding|wrote|asset" | sed 's/^/       /'
  fi
  python3 -c "import sys; sys.path.insert(0,'.'); from gestures_core.library import load_library as l; lib,e=l(); print('       gestures:', ', '.join(sorted(lib))); [print('       gesture file problem:', x) for x in e]"
  ok "check finished (nothing started). Details: $HERE/$OUT"
  exit 0
fi

# ---- run (foreground; Ctrl+C stops only this app)
APP=(gesture_app.py --mode "$MODE" --hand "$HAND" --asset "$ASSET" --out "$OUT" --kit-dir /workspace/.kit)
[ -n "$GESTURE" ] && APP+=(--gesture "$GESTURE")
[ "$JTEST" = 1 ] && APP+=(--joint-test)
[ "$HEADLESS" = 1 ] || [ -z "${DISPLAY:-}" ] && { [ -z "${DISPLAY:-}" ] && [ "$HEADLESS" = 0 ] && warn "no DISPLAY: running headless (use gesture_cli.py)"; APP+=(--headless); }
[ "$NOUI" = 1 ] && APP+=(--no-ui)
[ -n "$SPEED" ] && APP+=(--speed "$SPEED")
[ -n "$PASSIVE" ] && APP+=(--passive "$PASSIVE")
[ "$NOGRAV" = 1 ] && APP+=(--no-gravity)
[ -n "$EXIT_AFTER" ] && APP+=(--exit-after "$EXIT_AFTER")
LIB=$(find /isaac-sim /usr/local/lib /usr/lib -name 'libgfortran-040039e1.so*' 2>/dev/null | head -1)
[ -n "$LIB" ] && export LD_LIBRARY_PATH="$(dirname "$LIB")${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
say "starting Isaac Sim (first start can take minutes). Commands from another container shell:"
say "   cd $HERE && python3 gesture_cli.py list | play fist | freeze on | capture my_pose | test"
omni_python "${APP[@]}" 2>&1 | tee "$OUT/console.log"
say "finished. Results: $HERE/$OUT"
