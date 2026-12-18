#!/usr/bin/env bash
# Ubuntu, run once (no sudo):  bash install.sh
# Adds "Packman Launcher" to the application menu and, if a Desktop folder exists, to the desktop.
# Remove with:  bash install.sh --uninstall
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
APPS="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
ENTRY="$APPS/packman-launcher.desktop"
DESKTOP_DIR="$(xdg-user-dir DESKTOP 2>/dev/null || echo "$HOME/Desktop")"

if [ "${1:-}" = "--uninstall" ]; then
  rm -f "$ENTRY" "$DESKTOP_DIR/packman-launcher.desktop"
  echo "removed the menu entry and desktop icon (settings stay in ~/.config/packman-launcher)"
  exit 0
fi

command -v python3 >/dev/null || { echo "python3 not found: sudo apt install python3"; exit 1; }
python3 -c "import tkinter" 2>/dev/null || { echo "Tkinter missing: sudo apt install python3-tk"; exit 1; }
command -v git >/dev/null || echo "note: git not found; Download/Update need it (sudo apt install git)"
chmod +x "$HERE/packman-launcher.sh"
mkdir -p "$APPS"
cat > "$ENTRY" <<EOF
[Desktop Entry]
Type=Application
Name=Packman Launcher
Comment=Download, update and launch the AGIBOT G2 demos
Exec="$HERE/packman-launcher.sh"
Icon=utilities-terminal
Terminal=false
Categories=Development;
EOF
chmod +x "$ENTRY"
if [ -d "$DESKTOP_DIR" ]; then
  cp "$ENTRY" "$DESKTOP_DIR/packman-launcher.desktop"
  chmod +x "$DESKTOP_DIR/packman-launcher.desktop"
  gio set "$DESKTOP_DIR/packman-launcher.desktop" metadata::trusted true 2>/dev/null || true
fi
echo "installed: application menu -> Packman Launcher   (or run: $HERE/packman-launcher.sh)"
