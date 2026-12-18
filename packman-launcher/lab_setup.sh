#!/usr/bin/env bash
# Lab PC, one command: updates ~/Agibot-G2 to the current main and installs Packman Launcher.
#
#   bash <(curl -fsSL https://raw.githubusercontent.com/PasisHMM/Agibot-G2/main/packman-launcher/lab_setup.sh)
#
# Safe to run again. It starts no demo, does not touch the robot or Docker, and never discards work:
# uncommitted changes are kept (or it stops), and an old local main is saved as main-backup-<time>.
# Other clone folder:  AGIBOT_DIR=/path/to/Agibot-G2 bash lab_setup.sh
set -euo pipefail

DIR=${AGIBOT_DIR:-$HOME/Agibot-G2}
URL=${AGIBOT_URL:-https://github.com/PasisHMM/Agibot-G2.git}
say()  { echo "[setup] $*"; }
stop() { echo "[setup] STOPPED: $*" >&2; exit 1; }

[ "$EUID" != 0 ] || stop "run this without sudo"
command -v apt-get >/dev/null || stop "this script is for Ubuntu"

# ---------------------------------------------------------------- 1. packages
missing=()
command -v git >/dev/null || missing+=(git)
command -v python3 >/dev/null || missing+=(python3)
python3 -c "import tkinter" 2>/dev/null || missing+=(python3-tk)
if [ "${#missing[@]}" -gt 0 ]; then
  say "installing ${missing[*]} (asks for the PC password)"
  sudo apt-get install -y "${missing[@]}" || { sudo apt-get update && sudo apt-get install -y "${missing[@]}"; } \
    || stop "could not install ${missing[*]}"
fi

# ---------------------------------------------------------------- 2. code on main
if [ ! -e "$DIR" ]; then
  say "downloading the code into $DIR"
  git clone -q "$URL" "$DIR" || stop "download failed"
fi
g() { git -C "$DIR" "$@"; }
g rev-parse --git-dir >/dev/null 2>&1 || stop "$DIR exists but is not a git repository"
say "branch now: $(g rev-parse --abbrev-ref HEAD) at $(g log -1 --format='%h %s')"
if [ -n "$(g status --porcelain --untracked-files=no)" ]; then
  say "uncommitted changes found, they will be kept:"
  g status --short --untracked-files=no
fi
g fetch -q origin || stop "could not reach GitHub"

if g show-ref -q --verify refs/heads/main; then
  # local commits are fine only if main on GitHub already has them (same change or same title)
  while read -r mark sha; do
    [ "$mark" = + ] || continue
    title=$(g log -1 --format=%s "$sha")
    g log --format=%s origin/main | grep -Fxq -- "$title" \
      || stop "local main has a commit that is not on GitHub: $(g log -1 --format='%h %s' "$sha"). Nothing was changed. Push or move it first."
  done < <(g cherry origin/main main)
  if ! g merge-base --is-ancestor main origin/main; then
    backup=main-backup-$(date +%Y%m%d_%H%M%S)
    g branch "$backup" main
    say "old local main saved as branch $backup"
  fi
fi

if [ "$(g rev-parse --abbrev-ref HEAD)" = main ]; then
  g reset -q --keep origin/main || stop "uncommitted changes are in files that main updates. They are untouched. Commit or stash them, then run this again."
else
  # check the switch first, so a refusal leaves the branches as they were
  g switch -q --detach origin/main || stop "uncommitted changes are in files that main updates. They are untouched. Commit or stash them, then run this again."
  g branch -q -f main origin/main
  g switch -q main
fi
g branch -q --set-upstream-to=origin/main main
say "code ready: main at $(g log -1 --format='%h %s')"

# ---------------------------------------------------------------- 3. launcher
bash "$DIR/packman-launcher/install.sh"
for s in g2-shirt-color/sim/demo_full.sh g2-shirt-color/lab_g2/g2_demo.sh; do
  [ -f "$DIR/$s" ] || stop "$s is missing"
done

# ---------------------------------------------------------------- 4. what the demos need (only a look)
export PATH="$HOME/.local/bin:$PATH"
look() { if eval "$2" >/dev/null 2>&1; then say "OK       $1"; else say "MISSING  $1: $3"; fi; }
look "Docker" "docker info" "both demos need it (is the service running?)"
look "Genie Sim program" "command -v geniesim || ls ~/miniconda3/bin/geniesim ~/anaconda3/bin/geniesim 2>/dev/null | grep -q ." "the simulation needs it"
look "Llama 3.3 70B" "curl -s -m 5 http://127.0.0.1:11434/api/tags | grep -q 'llama3.3:70b'" "without it the robot only gives its fixed answers (sudo systemctl start ollama)"
say "DONE. Open 'Packman Launcher' from the app menu, or run: $DIR/packman-launcher/packman-launcher.sh"
