#!/usr/bin/env bash
# Package demo results into one portable archive (host or container).
#   bash sim/export_run.sh                          # newest outputs/full_demo_* folder
#   bash sim/export_run.sh outputs/full_demo_X [--no-frames]   # --no-frames = logs/JSON/CSV only (small)
# Writes outputs/<run>.tar.gz next to the folder. Nothing is deleted.
cd "$(dirname "$0")/.." || exit 1
RUN="${1:-}"; NOFRAMES=0
[ "${2:-}" = "--no-frames" ] || [ "${1:-}" = "--no-frames" ] && NOFRAMES=1
[ "$RUN" = "--no-frames" ] && RUN=""
[ -n "$RUN" ] || RUN=$(ls -dt outputs/full_demo_* 2>/dev/null | head -1)
[ -n "$RUN" ] && [ -d "$RUN" ] || { echo "no run folder found (outputs/full_demo_*)"; exit 1; }
RUN=${RUN%/}
ARCH="$RUN.tar.gz"
EXCL=()
[ "$NOFRAMES" = 1 ] && EXCL=(--exclude "$(basename "$RUN")/raw_frames" --exclude "$(basename "$RUN")/annotated_frames")
tar -C "$(dirname "$RUN")" "${EXCL[@]}" -czf "$ARCH" "$(basename "$RUN")" || { echo "tar failed"; exit 1; }
echo "archive: $(pwd)/$ARCH ($(du -h "$ARCH" | cut -f1))"
echo "replay on a laptop:  python run_images.py <run>/raw_frames --out outputs/replay   |   python llm_bridge.py --chat --perception <run>/perception.jsonl"
