#!/usr/bin/env bash
# Run ON THE PI:  bash ~/desk-assistant/deploy/install.sh
# Works on Raspberry Pi OS with desktop AND on Lite. (Not yet tested on real hardware.)
#  - installs dependencies and a systemd service for the backend
#  - desktop: autostarts Chromium via the desktop session
#  - lite:    console autologin on tty1 + `cage` (tiny Wayland compositor) running Chromium
set -euo pipefail
DIR="$(cd "$(dirname "$0")/.." && pwd)"
chmod +x "$DIR/deploy/kiosk.sh"

sudo apt-get update
sudo apt-get install -y python3-flask fonts-noto-cjk curl
[ -f "$DIR/.env" ] || cp "$DIR/.env.example" "$DIR/.env"

sudo tee /etc/systemd/system/desk-assistant.service >/dev/null <<UNIT
[Unit]
Description=Desk Assistant backend
After=network.target

[Service]
User=$USER
WorkingDirectory=$DIR
ExecStart=/usr/bin/python3 $DIR/app.py
Restart=always
RestartSec=2

[Install]
WantedBy=multi-user.target
UNIT
sudo systemd-analyze verify /etc/systemd/system/desk-assistant.service 2>/dev/null || true
sudo systemctl daemon-reload
sudo systemctl enable --now desk-assistant

if systemctl get-default | grep -q graphical; then
  echo ">> Desktop system detected"
  sudo apt-get install -y chromium || sudo apt-get install -y chromium-browser
  mkdir -p "$HOME/.config/autostart" "$HOME/.config/labwc"
  cat > "$HOME/.config/autostart/desk-assistant-kiosk.desktop" <<DESKTOP
[Desktop Entry]
Type=Application
Name=Desk Assistant Kiosk
Exec=$DIR/deploy/kiosk.sh
DESKTOP
  grep -qs "deploy/kiosk.sh" "$HOME/.config/labwc/autostart" || echo "$DIR/deploy/kiosk.sh &" >> "$HOME/.config/labwc/autostart"
else
  echo ">> Lite system detected (no desktop): installing cage + chromium"
  sudo apt-get install -y cage xwayland
  sudo apt-get install -y chromium || sudo apt-get install -y chromium-browser
  # Log in automatically on tty1 (raspi-config: Console Autologin).
  sudo raspi-config nonint do_boot_behaviour B2 || echo "!! Could not set autologin automatically: run 'sudo raspi-config' -> System Options -> Boot / Auto Login -> Console Autologin"
  # When tty1 logs in, start the kiosk inside cage. If cage exits you land on a normal prompt.
  if ! grep -qs "desk-assistant kiosk" "$HOME/.profile"; then
    cat >> "$HOME/.profile" <<PROFILE

# desk-assistant kiosk (Lite): start the UI on the touchscreen after autologin on tty1
if [ -z "\${WAYLAND_DISPLAY:-}" ] && [ -z "\${SSH_CONNECTION:-}" ] && [ "\$(tty)" = "/dev/tty1" ]; then
  cage -s -- "$DIR/deploy/kiosk.sh"
fi
PROFILE
  fi
fi

echo
echo "Done. Backend check:  curl -s 127.0.0.1:5000/api/state | head -c 200"
echo "Backend logs:         journalctl -u desk-assistant -f"
echo "Kiosk log:            cat /tmp/desk-assistant-kiosk.log"
echo "Now reboot to start the kiosk:  sudo reboot"
