#!/usr/bin/env bash
# Adds "DMX Show Planner" to the KDE application menu (current user only).
set -e
DIR="$(cd "$(dirname "$0")" && pwd)"
mkdir -p ~/.local/share/applications
cat > ~/.local/share/applications/dmx-show-planner.desktop <<DESK
[Desktop Entry]
Type=Application
Name=DMX Show Planner
Comment=Plan DMX light profiles, scenes and chases
Exec=python3 "$DIR/main.py" %f
Icon=preferences-desktop-color
Terminal=false
Categories=AudioVideo;Utility;
MimeType=application/x-dmxshow;
DESK
update-desktop-database ~/.local/share/applications 2>/dev/null || true
echo "Installed. Look for 'DMX Show Planner' in the application launcher."
