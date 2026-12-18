#!/usr/bin/env bash
# G2 shirt-color demo on the lab PC: ONE script for the whole lab guide (steps P0.1 ... P10.2).
# It does every SCRIPT step by itself and stops only where a person has to do something.
# Without --wave it NEVER moves the robot: it only reads the head camera.
# With --wave the robot's RIGHT ARM waves once after a greeting (person at least 1.5 m away, one wave at a time,
# 15 s apart, at most 20 per run). The script asks for the emergency-stop person first.
#
# Copy-paste into a normal terminal on the lab PC (Ctrl+Alt+T, then Ctrl+Shift+V, Enter):
#
#   bash <(curl -fsSL https://raw.githubusercontent.com/PasisHMM/Agibot-G2/main/g2-shirt-color/lab_g2/g2_demo.sh || wget -qO- https://raw.githubusercontent.com/PasisHMM/Agibot-G2/main/g2-shirt-color/lab_g2/g2_demo.sh)
#
# Options (add them after the closing bracket):
#   --stop       only stop the program, save the results, stop the container (P9.1, P10.1, P9.2)
#   --collect    only save the results for the team (P10.1)
#   --no-pull    do not update our code from GitHub (P7.1)
#   --keep       at the end leave the program and the container running
#   --wave       MOVES THE ROBOT: wave the right arm after a greeting (robot/lab_wave.sh, verified 2026-12-18)
#   -h, --help   this text
# Environment overrides: G2_IF=enp5s0 (network card), G2_REPO_URL=..., G2_TEXT_PREFIX="my name is",
#   G2_APP_CONFIG=configs/robot_face_exposure.yaml (extra config for the shirt-color program),
#   G2_DIALOGUE=llama (default: Packman dialogue with the local Llama on this PC) | template (fixed sentence only),
#   G2_LLM_MODEL=llama3.3:70b (Ollama model), G2_BRANCH=main (git branch of our code inside the container)

set -uo pipefail

# ------------------------------------------------------------------ settings
ROBOT_IP=10.42.1.101
PC_IP=10.42.1.50
CON=g2-debug
CT=g2dev
IMAGE=ubuntu:22.04
CODE_HOST="$HOME/g2_code"
REPO_URL=${G2_REPO_URL:-https://github.com/PasisHMM/Agibot-G2.git}
APP_DIR=/root/g2_code/Agibot-G2/g2-shirt-color      # inside the container
PORT=5001
PREFIX=${G2_TEXT_PREFIX:-my name is}
APP_CONFIG=${G2_APP_CONFIG:-}                       # optional extra config for g2_app.py, relative to APP_DIR
DIALOGUE=${G2_DIALOGUE:-llama}                      # llama | template
LLM_MODEL=${G2_LLM_MODEL:-}                         # empty = configs/llm.yaml (lab PC: llama3.3:70b)
BRANCH=${G2_BRANCH:-main}                           # our code's branch inside the container (P7.1)
OLLAMA_URL=http://127.0.0.1:11434                   # Ollama service on this PC (the container shares the network)
STAMP=$(date +%Y%m%d_%H%M%S)
LOGDIR="$HOME/g2_lab_results"
LOG="$LOGDIR/run_$STAMP.log"
COLORS="$LOGDIR/colors_$STAMP.csv"
CAM_OUT="$LOGDIR/camera_test_$STAMP.txt"            # full output of the camera test (P6.1)
APPLOG="outputs/app/app_$STAMP.log"                  # relative to APP_DIR

MODE=run; NO_PULL=0; KEEP=0; WAVE=${G2_WAVE:-0}
for a in "$@"; do
  case "$a" in
    --stop) MODE=stop;;
    --collect) MODE=collect;;
    --no-pull) NO_PULL=1;;
    --keep) KEEP=1;;
    --wave) WAVE=1;;
    -h|--help) echo "options: --stop | --collect | --no-pull | --keep | --wave   (see g2-shirt-color/lab_g2/README.md)"; exit 0;;
    *) echo "unknown option: $a (try --help)"; exit 1;;
  esac
done

mkdir -p "$LOGDIR"
exec > >(tee -a "$LOG") 2>&1

# ------------------------------------------------------------------ output helpers
B=$'\033[1m'; R=$'\033[1;31m'; G=$'\033[1;32m'; Y=$'\033[1;33m'; C=$'\033[1;36m'; N=$'\033[0m'
declare -A ST=()            # part -> OK / FAILED (for the summary)
CUR=""; APP_STARTED=0; CAMERA_LINE=""; DONE_COLLECT=0

step() { CUR=$1; echo; echo "${C}== $1 ${N}${B}$2${N}"; }
ok()   { echo "${G}   OK${N} $*"; }
info() { echo "   $*"; }
warn() { echo "${Y}   WARNING:${N} $*"; }
die() {  # message, fix
  echo; echo "${R}STOPPED at step ${CUR}:${N} $1"
  [ -n "${2:-}" ] && echo "${Y}What to do:${N} $2"
  echo "Full log: $LOG"
  ST[${CUR%%.*}]=FAILED
  exit 1
}
manual() {  # text -> wait for Enter
  echo; echo "${Y}👤 ${CUR} MANUAL:${N} $1"
  read -r -p "   Press Enter when done ... " _ </dev/tty || die "no keyboard input" "Run the command in a normal terminal window."
}
ask_yn() {  # question default(y/n) -> 0 for yes
  local q=$1 d=${2:-y} a hint="[Y/n]"
  [ "$d" = n ] && hint="[y/N]"
  while true; do
    read -r -p "${Y}👤 ${q} ${hint} ${N}" a </dev/tty || die "no keyboard input" "Run the command in a normal terminal window."
    a=${a:-$d}
    case "${a,,}" in y|yes|j|ja) return 0;; n|no|nein) return 1;; esac
  done
}

# ------------------------------------------------------------------ docker helpers
DOCKER=(docker)
dk()  { "${DOCKER[@]}" "$@"; }
cin() {  # run one step of the in-container script: cin <step> [VAR=value ...]
  local s=$1; shift
  local envs=(-e "APP_DIR=$APP_DIR" -e "REPO_URL=$REPO_URL" -e "NO_PULL=$NO_PULL" -e "STAMP=$STAMP" -e "PORT=$PORT"
              -e "BRANCH=$BRANCH")
  for kv in "$@"; do envs+=(-e "$kv"); done
  dk exec "${envs[@]}" "$CT" bash /tmp/g2lab.sh "$s" </dev/null
}
ct_running() { [ "$(dk inspect -f '{{.State.Running}}' "$CT" 2>/dev/null)" = true ]; }

summary() {
  {
    echo "G2 shirt-color lab run $STAMP on $(hostname)"
    for p in P3 P5 P6 P8; do echo "$p: ${ST[$p]:-not reached}"; done
    echo "camera test (P6.1): ${CAMERA_LINE:-none}"
    echo "last step: $CUR"
  } > "$LOGDIR/summary_$STAMP.txt"
}

collect() {  # P10.1: copy outputs/app + logs into ~/g2_lab_results/G2_results_<stamp>.tar.gz
  [ "$DONE_COLLECT" = 1 ] && return 0
  DONE_COLLECT=1
  local cur=$CUR; CUR=P10.1
  echo; echo "${C}== P10.1 ${N}${B}Save the results for the team${N}"
  summary
  local dir="$LOGDIR/G2_results_$STAMP"
  mkdir -p "$dir"
  if ct_running && cin has_outputs; then
    dk exec "$CT" tar -C "$APP_DIR" -czf - outputs/app </dev/null | tar -xzf - -C "$dir" \
      || warn "could not copy outputs/app from the container"
  else
    warn "no outputs/app found (the demo did not run, or the container is stopped)"
  fi
  cp "$LOG" "$LOGDIR/summary_$STAMP.txt" "$dir"/ 2>/dev/null
  cp "$CAM_OUT" "$dir"/ 2>/dev/null
  [ -f "$COLORS" ] && cp "$COLORS" "$dir"/
  tar -C "$LOGDIR" -czf "$dir.tar.gz" "$(basename "$dir")" && rm -rf "$dir"
  ok "results saved: $dir.tar.gz"
  info "Send this file to the project team."
  CUR=$cur
}

stop_app() {  # P9.1
  local cur=$CUR; CUR=P9.1
  echo; echo "${C}== P9.1 ${N}${B}Stop the program${N}"
  if ct_running; then
    cin stop && ok "program stopped, port $PORT closed" || warn "program did not stop cleanly"
  else
    info "container not running, nothing to stop"
  fi
  APP_STARTED=0; CUR=$cur
}

stop_container() {  # P9.2
  local cur=$CUR; CUR=P9.2
  echo; echo "${C}== P9.2 ${N}${B}Stop the container${N}"
  dk stop -t 5 "$CT" >/dev/null 2>&1 && ok "container $CT stopped" || info "container was not running"
  CUR=$cur
}

on_exit() {
  local rc=$?
  [ -n "${SUDO_KEEP:-}" ] && kill "$SUDO_KEEP" 2>/dev/null
  if [ "$MODE" = run ] && [ "$rc" != 0 ]; then
    [ "$APP_STARTED" = 1 ] && stop_app
    collect 2>/dev/null
  fi
  summary 2>/dev/null
}
on_int() {
  echo; warn "Ctrl+C pressed: stopping and saving the results"
  [ "$APP_STARTED" = 1 ] && stop_app
  collect
  exit 130
}
trap on_exit EXIT
trap on_int INT

# ------------------------------------------------------------------ the script that runs INSIDE the container
install_inner() {
  dk exec -i "$CT" sh -c 'cat > /tmp/g2lab.sh && chmod +x /tmp/g2lab.sh' <<'INNER'
#!/usr/bin/env bash
# written by g2_demo.sh; runs inside the g2dev container (Ubuntu 22.04)
export DEBIAN_FRONTEND=noninteractive PIP_ROOT_USER_ACTION=ignore
ROBOT_IP=10.42.1.101
ENV_SH=/root/.cache/agibot/app/env.sh
REPO_DIR=$(dirname "$APP_DIR")
SYS_EXPAT=/usr/lib/x86_64-linux-gnu/libexpat.so.1
# Source the GDK environment. The GDK puts its own lib/ first in LD_LIBRARY_PATH; its old libexpat breaks
# python3 ("undefined symbol: XML_SetHashSalt16Bytes"). Then, and only then, preload the system libexpat
# for the Python processes of THIS step (never written into env.sh). Workaround from the AgiBot partner.
load_gdk() {
  [ -f "$ENV_SH" ] || { echo "GDK not installed ($ENV_SH missing)"; return 1; }
  source "$ENV_SH"
  if ! python3 -c "import agibot_gdk" >/tmp/gdk_import.err 2>&1 \
     && grep -q XML_SetHashSalt16Bytes /tmp/gdk_import.err && [ -f "$SYS_EXPAT" ]; then
    export LD_PRELOAD="$SYS_EXPAT${LD_PRELOAD:+:$LD_PRELOAD}"
    echo "NOTE: GDK libexpat conflict -> using the system libexpat for this step (LD_PRELOAD)"
  fi
  return 0
}
cd /root
case "$1" in
p51)  # apt tools + protobuf + ping from the container
  need=0
  for c in curl git python3 pip ping ip ifconfig; do command -v "$c" >/dev/null || need=1; done
  dpkg -s libgl1 libglib2.0-0 >/dev/null 2>&1 || need=1
  python3 -c "import google.protobuf as p; assert p.__version__ == '5.28.3'" 2>/dev/null || need=1
  if [ "$need" = 1 ]; then
    apt-get update || exit 1
    apt-get install -y curl git python3 python3-pip iputils-ping iproute2 net-tools libexpat1 libgl1 libglib2.0-0 ca-certificates || exit 1
    pip install protobuf==5.28.3 || exit 1
  else
    echo "tools already installed (skipped)"
  fi
  ping -c 3 -W 2 "$ROBOT_IP" || exit 2 ;;
p52)  # GDK from the robot; reinstall when the robot's GDK changed (robot software update)
  # A robot update brings a new GDK server; an older GDK on this PC then times out on every arm move
  # ("Failed to get configmc_impl_config.json: response timeout"; seen 2026-12-18, robot 4.2.5 vs PC 4.1.5).
  # The installer has no version header, so its size is the fingerprint.
  MARK=/root/.cache/agibot/.installer_size
  remote=$(curl -fsSI -m 10 "http://$ROBOT_IP:8849/server_installer.tar.gz" | tr -d '\r' | awk 'tolower($1)=="content-length:" {print $2}')
  if [ -f "$ENV_SH" ] && [ -n "$remote" ] && [ "$(cat "$MARK" 2>/dev/null)" = "$remote" ]; then
    echo "GDK already installed and matches the robot (skipped)"; exit 0
  fi
  if [ -f "$ENV_SH" ]; then
    echo "robot GDK differs from the installed one (or unknown): reinstalling; old copy kept in ~/.cache/agibot/app.prev"
    grep -A1 "agibot_gdk" /root/.cache/agibot/app/.pkg_version 2>/dev/null | head -1
    rm -rf /root/.cache/agibot/app.prev && cp -a /root/.cache/agibot/app /root/.cache/agibot/app.prev || exit 1
  fi
  curl -fsSL "http://$ROBOT_IP:8849/install.sh" -o /tmp/gdk_install.sh || exit 1
  bash /tmp/gdk_install.sh || exit 1
  [ -n "$remote" ] && echo "$remote" > "$MARK"
  grep -A1 "agibot_gdk" /root/.cache/agibot/app/.pkg_version 2>/dev/null | head -1
  [ -f "$ENV_SH" ] ;;
p53)
  load_gdk && python3 -c "import agibot_gdk; print('GDK OK')" ;;  # T01
p61)  # read ONE camera picture, moves nothing (T02)
  load_gdk || exit 1
  python3 -u - <<'EOF'
# Order from the GDK Python API docs: gdk_init() -> Camera() -> ... -> close_camera() -> gdk_release().
# Releasing the GDK while the camera is still open ends in "std::system_error: Invalid argument".
import sys, time
import agibot_gdk as gdk
gdk.gdk_init()
cam = None
try:
    cam = gdk.Camera()
    time.sleep(3)   # the camera needs a few seconds to start
    img = cam.get_latest_image(gdk.CameraType.kHeadColor, 1000.0)
    if img is None:
        print("NO IMAGE", flush=True)
        sys.exit(3)
    print("CAMERA OK:", img.width, "x", img.height, img.size, "bytes", img.encoding, flush=True)
finally:
    if cam is not None:
        try:
            cam.close_camera()
        except Exception as e:
            print("close_camera failed:", repr(e), flush=True)
    try:
        gdk.gdk_release()
    except Exception as e:
        print("gdk_release failed:", repr(e), flush=True)
EOF
  ;;
p71)  # clone once, pull every time
  git config --global --add safe.directory "$REPO_DIR" 2>/dev/null
  mkdir -p "$(dirname "$REPO_DIR")"
  if [ ! -d "$REPO_DIR/.git" ]; then
    git clone "$REPO_URL" "$REPO_DIR" || exit 1
  fi
  if [ "$NO_PULL" != 1 ]; then
    B=${BRANCH:-main}
    if [ "$(git -C "$REPO_DIR" rev-parse --abbrev-ref HEAD)" != "$B" ]; then
      git -C "$REPO_DIR" fetch origin "$B" && git -C "$REPO_DIR" checkout -q -B "$B" "origin/$B" \
        || echo "WARNING: could not switch to branch $B, using $(git -C "$REPO_DIR" rev-parse --abbrev-ref HEAD)"
    fi
    git -C "$REPO_DIR" pull --ff-only origin "$B" || echo "WARNING: git pull failed, using the code that is already there"
  fi
  echo "code: branch $(git -C "$REPO_DIR" rev-parse --abbrev-ref HEAD) at $(git -C "$REPO_DIR" log -1 --format=%h)"
  [ -f "$APP_DIR/g2_app.py" ] ;;
p72)  # python packages
  check() { python3 -c "import ultralytics, cv2, torch" 2>/dev/null; }
  if check; then echo "python packages already installed (skipped)"; exit 0; fi
  cd "$APP_DIR" || exit 1
  pip install torch==2.14.0 torchvision==0.29.0 --index-url https://download.pytorch.org/whl/cpu \
    || pip install torch torchvision --index-url https://download.pytorch.org/whl/cpu || exit 1
  pip install -r requirements.txt || {
    echo "requirements.txt did not install on this Python, using the fallback list"
    pip install ultralytics==8.4.145 opencv-python pyyaml lap || exit 1; }
  check ;;
p72gdk)  # T03-T05: GDK + OpenCV + PyTorch + YOLO load together, in both import orders
  load_gdk || exit 1
  for mods in "agibot_gdk, cv2" "agibot_gdk, torch" "agibot_gdk, torch, cv2, ultralytics" "torch, cv2, ultralytics, agibot_gdk"; do
    if python3 -c "import $mods" >/tmp/imp.err 2>&1; then
      echo "OK import $mods"
    else
      echo "IMPORT FAILED: import $mods"; tail -5 /tmp/imp.err; exit 4
    fi
  done ;;
p73)
  cd "$APP_DIR" || exit 1
  [ -f models/yolov8n-pose.pt ] && { echo "model already there (skipped)"; exit 0; }
  python3 scripts/download_models.py && [ -f models/yolov8n-pose.pt ] ;;
run_app)  # P8.1, started with 'docker exec -d'
  cd "$APP_DIR" || exit 1
  mkdir -p outputs/app
  load_gdk >> "outputs/app/app_$STAMP.log" 2>&1 || exit 1
  WAVE_ARGS=()
  [ "${WAVE:-0}" = 1 ] && WAVE_ARGS=(--gesture command --gesture-cmd "bash robot/lab_wave.sh" --gesture-confirm-estop)
  exec python3 -u g2_app.py --source g2 --tts print --asr none --port "$PORT" --save-raw ${APP_CONFIG:+--config "$APP_CONFIG"} \
    --dialogue "${DIALOGUE:-template}" ${LLM_MODEL:+--llm-model "$LLM_MODEL"} "${WAVE_ARGS[@]}" \
    </dev/null >> "outputs/app/app_$STAMP.log" 2>&1 ;;
app_running)
  pgrep -f "g2_app.py" >/dev/null ;;
stop)  # P9.1
  pkill -INT -f "g2_app.py" 2>/dev/null
  for _ in $(seq 20); do pgrep -f "g2_app.py" >/dev/null || break; sleep 0.5; done
  pkill -KILL -f "g2_app.py" 2>/dev/null
  sleep 0.5
  ! curl -s -m 2 "http://localhost:$PORT/result" >/dev/null ;;
result)
  curl -s -m 3 "http://localhost:$PORT/result" ;;
trigger)
  body=$(python3 -c 'import json, sys; print(json.dumps({"text": sys.argv[1]}))' "$TEXT")
  curl -s -m 5 -X POST "http://localhost:$PORT/trigger" -H 'Content-Type: application/json' -d "$body" ;;
counts)  # "<results.jsonl lines> <trigger jpgs>"
  cd "$APP_DIR/outputs/app" 2>/dev/null || { echo "0 0"; exit 0; }
  echo "$(cat results.jsonl 2>/dev/null | wc -l) $(ls -1 ./*_trigger.jpg 2>/dev/null | wc -l)" ;;
newresults)  # results.jsonl entries after line FROM: "<time>\t<name>\t<sentence>" (one per line)
  python3 - "$APP_DIR/outputs/app/results.jsonl" "$FROM" <<'PY'
import json, sys
try:
    lines = open(sys.argv[1]).read().splitlines()[int(sys.argv[2]):]
except OSError:
    lines = []
for line in lines:
    try:
        d = json.loads(line)
    except ValueError:
        continue
    clean = lambda v: str(v or "").replace("\t", " ").replace("\n", " ")
    if (d.get("dialogue") or {}).get("intent") not in (None, "intro", "visual"):
        continue    # Packman small talk / general questions: no shirt color to check
    print("\t".join([clean(d.get("time")), clean(d.get("name")) or "?", clean(d.get("sentence"))]))
PY
  ;;
loglines)
  wc -l < "$APP_DIR/outputs/app/app_$STAMP.log" 2>/dev/null || echo 0 ;;
logfrom)  # print the app log from line FROM
  tail -n +"$FROM" "$APP_DIR/outputs/app/app_$STAMP.log" 2>/dev/null ;;
has_outputs)
  [ -d "$APP_DIR/outputs/app" ] ;;
*) echo "unknown step $1"; exit 9 ;;
esac
INNER
}

# ================================================================== start
echo "${B}G2 shirt-color demo – lab script (run $STAMP)${N}"
echo "Log file: $LOG"
echo "This script never moves the robot. It only reads the head camera."

CUR=P0
[ "$EUID" = 0 ] && die "do not start this script with sudo or as root" "Open a normal terminal (Ctrl+Alt+T) and paste the command again, without 'sudo'."
[ -f /.dockerenv ] && die "you are inside a container" "Close this terminal, open a new one with Ctrl+Alt+T (prompt sf@...), and paste the command again."
[ -r /dev/tty ] || die "no terminal for questions" "Run the command in a normal terminal window."
command -v docker >/dev/null || die "docker is not installed on this PC" "Contact the project team."

# docker access: normal user, or sudo as a fallback (one password for the whole run)
need_sudo=0
docker info >/dev/null 2>&1 || need_sudo=1
if [ "$MODE" = run ] || [ "$need_sudo" = 1 ]; then
  echo
  echo "${Y}👤 The PC password may be asked now (for the network setup). Nothing appears while you type: that is normal.${N}"
  sudo -v || die "sudo password not accepted" "Type the PC user password again (ask the project team if you do not know it)."
  ( while sleep 60; do sudo -n true 2>/dev/null || exit; done ) &
  SUDO_KEEP=$!
fi
if [ "$need_sudo" = 1 ]; then
  if sudo docker info >/dev/null 2>&1; then
    DOCKER=(sudo docker)
    warn "your user cannot use docker directly, using 'sudo docker' for this run."
    info "Permanent fix (once): sudo usermod -aG docker \$USER  then log out and in again."
  else
    die "docker does not answer" "Is the Docker service running? Try: sudo systemctl start docker"
  fi
fi

# ------------------------------------------------------------------ --stop / --collect
if [ "$MODE" != run ]; then
  if ! ct_running; then dk start "$CT" >/dev/null 2>&1 || die "container $CT not found" "Nothing to stop or collect."; fi
  install_inner || die "could not prepare the container"
  [ "$MODE" = stop ] && stop_app
  collect
  [ "$MODE" = stop ] && stop_container
  exit 0
fi

# ------------------------------------------------------------------ Part 0: safety (manual)
step P0 "Safety (person)"
cat <<EOF
   Check ALL of these:
   P0.1  The robot is switched on and fully started: face screen on, tablet shows the home screen.
   P0.2  Nobody stands within reach of the arms. One person stays next to the EMERGENCY STOP.
   P0.3  No other robot example programs are started (e.g. mc_example.py). They move the arms.
   P0.4  The robot's own "grasp demo" is NOT running. (Not sure? Ask the project team.)
EOF
ask_yn "Are all four points true?" n || die "safety check not confirmed" "Fix the point that is not true, then start the script again."
if [ "$WAVE" = 1 ]; then
  cat <<EOF
   WAVE IS ON (--wave): after each greeting the robot's RIGHT ARM waves once (about 25 s), only when the
   greeted person stands at least 1.5 m from the camera. Keep everybody 1.5 m away from the robot and keep
   the person at the EMERGENCY STOP for the whole run.
EOF
  if ask_yn "Wave on: is the emergency stop manned and nobody within 1.5 m of the robot?" n; then
    ok "wave ON: the right arm waves after a greeting"
  else
    WAVE=0; warn "wave OFF for this run: the robot will not move"
  fi
fi
ST[P0]=OK

# ------------------------------------------------------------------ Part 1: cable
step P1.1 "Plug in the cable (person)"
manual "Open the robot's interface panel. Plug the cable into the port labelled ${B}Debug${N}. Plug the other end into the network port at the back of this PC."

command -v nmcli >/dev/null || die "nmcli not found" "This PC needs NetworkManager. Contact the project team."
SAVED_IF=$(nmcli -g connection.interface-name con show "$CON" 2>/dev/null || true)

step P1.2 "Wait for the cable link"
cable_cands() {  # ethernet cards with a cable, without the PC's normal internet
  local dev type state
  while IFS=: read -r dev type state; do
    [ "$type" = ethernet ] || continue
    [ "$state" = unavailable ] && continue
    [ "$(cat "/sys/class/net/$dev/carrier" 2>/dev/null)" = 1 ] || [ "$state" = connected ] || continue
    if [ "$dev" != "$SAVED_IF" ] && ip route show default dev "$dev" 2>/dev/null | grep -q .; then continue; fi
    echo "$dev"
  done < <(nmcli -t -f DEVICE,TYPE,STATE device status)
}
IF=${G2_IF:-}
CANDS=()
if [ -z "$IF" ]; then
  for i in $(seq 30); do
    mapfile -t CANDS < <(cable_cands)
    [ "${#CANDS[@]}" -gt 0 ] && break
    [ "$i" = 1 ] && info "waiting for the cable link (up to 60 s) ..."
    sleep 2
  done
  [ "${#CANDS[@]}" -gt 0 ] || die "no network card sees the robot cable" \
    "Check that the cable is in the robot's Debug port and in the PC, and that the robot is on. Then start the script again."
fi
ok "link is up"

# ------------------------------------------------------------------ Part 2: fixed address
step P2.1 "Find the network card"
if [ -z "$IF" ]; then
  for d in "${CANDS[@]}"; do [ "$d" = "$SAVED_IF" ] && IF=$d; done
  if [ -z "$IF" ] && [ "${#CANDS[@]}" = 1 ]; then IF=${CANDS[0]}; fi
  if [ -z "$IF" ]; then
    echo "   Several network cards have a cable:"
    for i in "${!CANDS[@]}"; do echo "     $((i+1))) ${CANDS[$i]}"; done
    echo "   Tip: unplug the robot cable, run 'nmcli device status' in another terminal, plug it in again: the card whose STATE changes is the right one."
    while [ -z "$IF" ]; do
      read -r -p "${Y}👤 Number of the card that goes to the robot: ${N}" n </dev/tty || die "no keyboard input"
      [[ "$n" =~ ^[0-9]+$ ]] && [ "$n" -ge 1 ] && [ "$n" -le "${#CANDS[@]}" ] && IF=${CANDS[$((n-1))]}
    done
  fi
fi
[ -d "/sys/class/net/$IF" ] || die "network card '$IF' does not exist" "Unset G2_IF or give the right name from 'nmcli device status'."
ok "network card: $IF"

step P2.2 "Fixed address $PC_IP on $IF (connection '$CON')"
if nmcli -t -f NAME con show | grep -qx "$CON"; then
  if [ "$SAVED_IF" != "$IF" ]; then
    info "connection '$CON' exists for '${SAVED_IF:-?}', moving it to '$IF'"
    sudo nmcli con modify "$CON" connection.interface-name "$IF" || die "could not change '$CON'" \
      "Run: sudo nmcli con delete $CON   and start the script again."
  else
    info "connection '$CON' already exists (skipped create)"
  fi
else
  sudo nmcli con add type ethernet ifname "$IF" con-name "$CON" \
    ipv4.method manual ipv4.addresses "$PC_IP/24" ipv4.never-default yes ipv6.method disabled \
    || die "could not create '$CON'" "Contact the project team with the log file."
fi
if ! ip -4 addr show dev "$IF" | grep -q "inet $PC_IP/"; then
  sudo nmcli con up "$CON" || die "Connection activation failed" \
    "Wrong card? Run: sudo nmcli con delete $CON   then start the script again and pick the other card."
  sleep 2
fi
ip -4 addr show dev "$IF" | grep -q "inet $PC_IP/" || die "$IF has no address $PC_IP" "Run: sudo nmcli con up $CON   and check the output."
ok "$IF has $PC_IP"

# ------------------------------------------------------------------ Part 3: ping
step P3.1 "Ping the robot ($ROBOT_IP)"
pinged=0
for i in $(seq 12); do
  if ping -c 2 -W 2 "$ROBOT_IP" >/dev/null 2>&1; then pinged=1; break; fi
  info "no answer yet (robot still starting?) – try $i/12"
  sleep 5
done
[ "$pinged" = 1 ] || die "Destination Host Unreachable – the robot does not answer" \
  "Cable must be in the robot's Debug port. Is the robot fully started? Then start the script again."
ok "robot answers"
if timeout 3 bash -c "</dev/tcp/$ROBOT_IP/22" 2>/dev/null; then info "(P3.2) robot SSH port is open"; else info "(P3.2) robot SSH port not open yet (not needed)"; fi
ST[P3]=OK

# ------------------------------------------------------------------ Part 4: container
step P4.1 "Work container '$CT'"
create_ct() {
  mkdir -p "$CODE_HOST"
  dk run -d --name "$CT" --network host -v "$CODE_HOST:/root/g2_code" "$IMAGE" sleep infinity >/dev/null \
    || die "could not create the container" "Is there internet for the first download of $IMAGE? Check the log."
}
recreate_ct() {
  ask_yn "$1 Delete it and make a new one? (our code in ~/g2_code is kept; installs are redone, ~15 min)" y \
    || die "$1" "Run: docker rm -f $CT   and start the script again."
  dk rm -f "$CT" >/dev/null; create_ct
}
if ! dk ps -a --format '{{.Names}}' | grep -qx "$CT"; then
  info "first time: creating it (downloads Ubuntu 22.04)"
  create_ct
else
  info "container exists (skipped create)"
fi
[ "$(dk inspect -f '{{.HostConfig.NetworkMode}}' "$CT")" = host ] || recreate_ct "Container '$CT' was made without --network host."

step P4.2 "Start the container"
if ! ct_running; then dk start "$CT" >/dev/null; sleep 2; fi
ct_running || recreate_ct "Container '$CT' does not stay running."
ct_running || die "container does not start" "Run: docker logs $CT   and send the output to the team."
install_inner || die "could not copy the step script into the container"
ok "container running"

# ------------------------------------------------------------------ Part 5: robot software
step P5.1 "Basic tools in the container (first time: a few minutes)"
cin p51; rc=$?
[ "$rc" = 2 ] && die "Ping works on the PC but not in the container" "The container needs --network host: run  docker rm -f $CT  and start the script again."
[ "$rc" = 0 ] || die "installing the basic tools failed" "Is there internet on this PC? Check the log, start the script again."
ok "tools ready, robot reachable from the container"

step P5.2 "Robot developer kit (GDK) from the robot"
cin p52 || die "curl install.sh failed – GDK not installed" "The robot is not reachable on port 8849. Is it fully started? Start the script again."
ok "GDK installed"

step P5.3 "Load and test the GDK"
gdk_out=$(cin p53 2>&1)
[[ "$gdk_out" == *"GDK OK"* ]] || { echo "$gdk_out"; die "ModuleNotFoundError: agibot_gdk" "Contact the project team with the log file."; }
ok "GDK OK"
ST[P5]=OK

# ------------------------------------------------------------------ Part 6: camera
step P6.1 "Camera test (reads one picture, moves nothing)"
cam_test() {
  cin p61 > "$CAM_OUT" 2>&1
  # only lines that START with the marker: bash repeats the Python source when a process crashes
  CAMERA_LINE=$(grep -E "^(CAMERA OK|NO IMAGE)" "$CAM_OUT" | tail -1)
  [ -z "$CAMERA_LINE" ] && CAMERA_LINE=$(grep -E "Error|error|Aborted|terminate" "$CAM_OUT" | grep -v "^ " | tail -1)
  [[ "$CAMERA_LINE" == "CAMERA OK"* ]]
}
if ! cam_test; then
  echo "   --- camera test output ---"; tail -15 "$CAM_OUT"
  warn "${CAMERA_LINE:-no answer from the camera} – waiting 30 s and trying again"
  sleep 30
  cam_test || die "camera test: ${CAMERA_LINE:-no image}" \
    "Make sure the grasp demo is not running on the robot (P0.4). If it still fails, contact the team."
fi
ok "$CAMERA_LINE"
if grep -qE "terminate called|Aborted|gdk_release failed|close_camera failed" "$CAM_OUT"; then
  warn "the picture arrived, but the GDK did not close cleanly (details: $CAM_OUT). The demo can continue."
fi
ST[P6]=OK

# ------------------------------------------------------------------ Part 7: code + model
step P7.1 "Our code from GitHub"
cin p71 || die "could not download the project code" "Is there internet on this PC? Start the script again."
ok "code ready"

step P7.2 "Python packages (first time: 5–15 minutes)"
cin p72 || die "installing the Python packages failed" "Check the internet and the log; start the script again (it continues where it stopped)."
ok "ultralytics, cv2, torch importable"
cin p72gdk; rc=$?
[ "$rc" = 0 ] || die "the robot library (GDK) and YOLO/PyTorch/OpenCV do not load together" \
  "Do not change anything. Send the results file to the project team (the lines above show which import failed)."
ok "GDK + OpenCV + PyTorch + YOLO load together"

step P7.3 "YOLO model"
cin p73 || die "model download failed" "Is there internet on this PC? Start the script again."
ok "models/yolov8n-pose.pt present"

# ------------------------------------------------------------------ Part 8: demo
step P8.0 "Packman dialogue (local Llama on this PC)"
if [ "$DIALOGUE" = llama ]; then
  want=${LLM_MODEL:-llama3.3:70b}
  tags=$(curl -s -m 3 "$OLLAMA_URL/api/tags" 2>/dev/null)
  if [ -z "$tags" ]; then
    warn "Ollama is not running ($OLLAMA_URL): greetings and 'how was your day' still work, other questions get a short fallback. Start it: sudo systemctl start ollama"
  elif [[ "$tags" != *"\"$want\""* ]]; then
    warn "Ollama runs, but the model $want is not installed (ollama list). Other questions get a short fallback."
  else
    ok "Llama $want ready: the robot answers questions as Packman (first answer can take 1-2 min while the model loads)"
  fi
else
  info "fixed sentences only (G2_DIALOGUE=$DIALOGUE)"
fi

step P8.1 "Start the shirt-color program"
cin app_running && { info "an old copy of the program is running, stopping it first"; cin stop >/dev/null; }
# results.jsonl lines from EARLIER runs. Counted before the program starts, so web-page answers given at any
# time in this run (also while P8.3 waits) are asked about later.
read -r SEEN _ < <(cin counts)
[ -n "$APP_CONFIG" ] && info "extra program config: $APP_CONFIG"
dk exec -d -e "APP_DIR=$APP_DIR" -e "STAMP=$STAMP" -e "PORT=$PORT" -e "APP_CONFIG=$APP_CONFIG" \
  -e "DIALOGUE=$DIALOGUE" -e "LLM_MODEL=$LLM_MODEL" -e "WAVE=$WAVE" "$CT" bash /tmp/g2lab.sh run_app \
  || die "could not start g2_app.py"
APP_STARTED=1
ready=0
for i in $(seq 90); do
  if cin logfrom FROM=1 | grep "^ready\." >/dev/null; then ready=1; break; fi
  if [ "$i" -gt 3 ] && ! cin app_running; then break; fi
  sleep 1
done
if [ "$ready" != 1 ]; then
  echo "   --- last lines of the program ---"; cin logfrom FROM=1 | tail -20
  die "the program did not reach 'ready.'" "Send the lines above (or the log file) to the project team."
fi
sleep 2
cin result >/dev/null || die "web page on port $PORT does not answer" "Start the script again."
ok "program ready, log: ~/g2_code/Agibot-G2/g2-shirt-color/$APPLOG"

step P8.2 "Open the web page http://localhost:$PORT"
if [ -n "${DISPLAY:-}${WAYLAND_DISPLAY:-}" ] && command -v xdg-open >/dev/null; then
  xdg-open "http://localhost:$PORT" >/dev/null 2>&1 &
  ok "browser opened"
else
  warn "cannot open the browser from here: open Firefox and go to http://localhost:$PORT"
fi

step P8.3 "Live picture"
if ! ask_yn "In the browser: do you see the live camera picture from the robot's head?" y; then
  warn "no picture: reload the page (F5). Use exactly http://localhost:$PORT"
  ask_yn "Do you see it now?" y || die "no live picture in the browser" "Send the log file to the project team."
fi

echo "time,name,robot_sentence,color_correct,real_shirt_color,asked_from" > "$COLORS"
people=0; answered=0

ask_color() {  # name sentence time source -> P8.6 + P10.2, one line in colors_<stamp>.csv
  local correct real
  CUR=P8.6
  if ask_yn "P8.6 Is the named shirt color correct?" y; then correct=yes; else correct=no; fi
  read -r -p "${Y}👤 P10.2 Real shirt color of $1 (one word, Enter = skip): ${N}" real </dev/tty
  printf '%s,"%s","%s",%s,"%s",%s\n' "$3" "${1//\"/}" "${2//\"/}" "$correct" "${real//\"/}" "$4" >> "$COLORS"
}

record_web() {  # answers to questions typed on the web page (or in the app) since the last check
  local now t n sen
  read -r now _ < <(cin counts)
  [ "${now:-0}" -gt "$SEEN" ] || return 0
  echo; info "$((now - SEEN)) answer(s) came from the web page. Please check them too:"
  while IFS=$'\t' read -r t n sen; do
    echo; echo "   ${B}$n (${t#* }): ROBOT: $sen${N}"
    answered=$((answered+1))
    ask_color "$n" "$sen" "${t#* }" web </dev/tty
  done < <(cin newresults "FROM=$SEEN")
  SEEN=$now
}

info "You can also ask on the web page (e.g. 'hi, I am Tom'). The script asks for the real color of those answers too."
[ "$DIALOGUE" = llama ] && info "Talk to Packman on the web page too: 'How was your day?', 'What color is my shirt?', 'Who is Donald Trump?', 'Tell me a joke.' (answers in the app log)"
while true; do
  record_web
  CUR=P8.4
  echo
  read -r -p "${Y}👤 P8.4 Name of the next person (Enter = Anna, q = finish): ${N}" name </dev/tty || name=q
  [ "${name,,}" = q ] && break
  name=${name:-Anna}
  manual "$name: stand 1 to 3 m in front of the robot, facing its head (shoulders and hips visible, good light)."

  CUR=P8.5
  read -r before_res before_jpg < <(cin counts)
  from=$(( $(cin loglines) + 1 ))
  cin trigger "TEXT=$PREFIX $name" >/dev/null || warn "trigger request failed"
  info "trigger sent: \"$PREFIX $name\" – analysing ..."
  sentence=""
  for _ in $(seq 20); do
    sentence=$(cin logfrom "FROM=$from" | grep -m1 "^ROBOT:" | sed 's/^ROBOT: *//')
    [ -n "$sentence" ] && break
    sleep 0.5
  done
  people=$((people+1))
  if [ -z "$sentence" ]; then
    warn "no answer within 10 s. Is the person in the picture? Wait 3 s and try again."
    continue
  fi
  answered=$((answered+1))
  echo; echo "   ${B}ROBOT: $sentence${N}"

  ask_color "$name" "$sentence" "$(date +%H:%M:%S)" script

  CUR=P8.7
  read -r after_res after_jpg < <(cin counts)
  SEEN=$after_res   # this answer is recorded; only answers asked elsewhere are left for record_web
  if [ "$after_res" -gt "$before_res" ] && [ "$after_jpg" -gt "$before_jpg" ]; then
    ok "saved: new line in results.jsonl and a new *_trigger.jpg"
  else
    warn "result files did not grow (results.jsonl $before_res→$after_res, pictures $before_jpg→$after_jpg)"
  fi
done
record_web
CUR=P8
if [ "$answered" -gt 0 ]; then ST[P8]=OK; else ST[P8]="no answer received ($people tries)"; fi

# ------------------------------------------------------------------ Part 9 + 10: stop, save
if [ "$KEEP" = 1 ] || ! ask_yn "Finish now: stop the program, save the results and stop the container?" y; then
  collect
  info "Program still running. To stop later, paste the same command with  --stop  at the end."
  APP_STARTED=0
  exit 0
fi
stop_app
collect
stop_container
CUR=P9.3
echo; echo "${Y}👤 P9.3 MANUAL:${N} Unplug the cable. The robot can be switched off as usual."
echo
echo "${G}${B}Finished.${N} Send ${B}$LOGDIR/G2_results_$STAMP.tar.gz${N} to the project team."
