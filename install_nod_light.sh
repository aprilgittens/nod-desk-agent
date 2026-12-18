#!/bin/bash
# Installs nod_light.py as a macOS Launch Agent: it starts when you log in,
# runs in the background, and is restarted if it ever stops.
#
#   bash install_nod_light.sh             install (or update) and start it
#   bash install_nod_light.sh uninstall   stop it and remove it
#
# Logs: ~/Library/Logs/nod-light.log

set -euo pipefail

LABEL="com.nod-light.bridge"
APP_DIR="$HOME/Library/Application Support/nod-light"
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"
LOG="$HOME/Library/Logs/nod-light.log"
DOMAIN="gui/$(id -u)"

launchctl bootout "$DOMAIN/$LABEL" 2>/dev/null || true

if [[ "${1:-}" == "uninstall" ]]; then
  rm -f "$PLIST"
  rm -rf "$APP_DIR"
  echo "Removed. The light bridge no longer runs at login."
  exit 0
fi

SCRIPT_SOURCE="$(cd "$(dirname "$0")" && pwd)/nod_light.py"
[[ -f "$SCRIPT_SOURCE" ]] || { echo "Put this next to nod_light.py and run it again."; exit 1; }

PYTHON="$(command -v python3)"
"$PYTHON" -c "import psycopg, serial" 2>/dev/null || {
  echo "Installing the Python packages it needs…"
  "$PYTHON" -m pip install --user "psycopg[binary]" pyserial
}

mkdir -p "$APP_DIR" "$HOME/Library/LaunchAgents" "$HOME/Library/Logs"
cp "$SCRIPT_SOURCE" "$APP_DIR/nod_light.py"

cat > "$PLIST" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>$LABEL</string>
  <key>ProgramArguments</key>
  <array>
    <string>$PYTHON</string>
    <string>-u</string>
    <string>$APP_DIR/nod_light.py</string>
  </array>
  <key>RunAtLoad</key><true/>
  <key>KeepAlive</key><true/>
  <key>StandardOutPath</key><string>$LOG</string>
  <key>StandardErrorPath</key><string>$LOG</string>
</dict>
</plist>
EOF

launchctl bootstrap "$DOMAIN" "$PLIST"
echo "Installed. It's running now and will start every time you log in."
echo "Watch it with: tail -f \"$LOG\""