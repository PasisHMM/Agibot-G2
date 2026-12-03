#!/usr/bin/env bash
# HOST (lab Linux PC): stop the Genie Sim container started by lab_start.sh.
HERE="$(cd "$(dirname "$0")/.." && pwd)"
CONTAINER=${CONTAINER:-geniesim3}
export PATH="$HOME/.local/bin:$PATH"
GENIESIM=$(command -v geniesim || ls "$HOME"/miniconda3/bin/geniesim "$HOME"/anaconda3/bin/geniesim 2>/dev/null | head -1)
GENIE="${GENIE_DIR:-}"
for cand in "$GENIE" "$(cd "$HERE/../.." 2>/dev/null && pwd)" "$HOME/geniesim_workspace/genie_sim" "$HOME/genie_sim"; do
  [ -n "$cand" ] && [ -f "$cand/VERSION" ] && { GENIE="$cand"; break; }
done
if [ -n "$GENIESIM" ] && [ -n "$GENIE" ]; then
  (cd "$GENIE" && "$GENIESIM" docker5.1 down)
else
  docker stop "$CONTAINER"
fi
