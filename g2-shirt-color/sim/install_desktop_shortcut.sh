#!/usr/bin/env bash
# HOST (lab Linux PC), run ONCE:  bash sim/install_desktop_shortcut.sh
# Creates two desktop icons (and app-menu entries):
#   "G2 Shirt Color Demo"  -> opens a terminal and runs sim/lab_start.sh (container + demo)
#   "G2 Shirt Color Stop"  -> stops the Genie Sim container
HERE="$(cd "$(dirname "$0")/.." && pwd)"
[ -d /isaac-sim ] && { echo "run this on the HOST, not inside the container"; exit 1; }
chmod +x "$HERE"/sim/*.sh

# a terminal program that exists on this PC
TERM_CMD=""
for t in gnome-terminal konsole xfce4-terminal x-terminal-emulator xterm; do
  command -v "$t" >/dev/null && { TERM_CMD=$t; break; }
done
[ -n "$TERM_CMD" ] || { echo "no terminal program found (gnome-terminal / konsole / xterm)"; exit 1; }
# Desktop-entry Exec lines only understand double quotes, so the icon calls a small wrapper script
case "$TERM_CMD" in
  gnome-terminal) PRE='gnome-terminal --title="%s" --' ;;
  konsole)        PRE='konsole -p tabtitle="%s" -e' ;;
  xfce4-terminal) PRE='xfce4-terminal --title="%s" -x' ;;
  *)              PRE="$TERM_CMD -T \"%s\" -e" ;;
esac

make_entry() {  # name action file
  local name=$1 action=$2 file=$3
  cat > "$file" <<EOF
[Desktop Entry]
Type=Application
Name=$name
Comment=G2 Shirt Color (SF09): $action
Exec=$(printf "$PRE" "$name") bash -i "$HERE/sim/lab_terminal.sh" $action
Icon=utilities-terminal
Terminal=false
Categories=Development;
EOF
  chmod +x "$file"
  command -v gio >/dev/null && gio set "$file" metadata::trusted true 2>/dev/null
}

DESK=$(xdg-user-dir DESKTOP 2>/dev/null || echo "$HOME/Desktop")
mkdir -p "$DESK" "$HOME/.local/share/applications"
for spec in "G2 Shirt Color Demo|start|g2-shirt-color-demo" "G2 Shirt Color Stop|stop|g2-shirt-color-stop"; do
  IFS='|' read -r name action id <<< "$spec"
  make_entry "$name" "$action" "$DESK/$id.desktop"
  make_entry "$name" "$action" "$HOME/.local/share/applications/$id.desktop"
done
echo "Desktop icons created in $DESK (terminal: $TERM_CMD)."
echo "If double-clicking does nothing: right-click the icon -> 'Allow Launching'."
