#!/usr/bin/env bash
# Start Packman Launcher (Ubuntu). Needs only python3 and python3-tk.
HERE="$(cd "$(dirname "$(readlink -f "$0")")" && pwd)"
command -v python3 >/dev/null || { echo "python3 not found: sudo apt install python3"; exit 1; }
python3 -c "import tkinter" 2>/dev/null || { echo "Tkinter missing: sudo apt install python3-tk"; exit 1; }
cd "$HERE" && exec python3 -m packman_launcher "$@"
