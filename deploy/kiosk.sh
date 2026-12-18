#!/usr/bin/env bash
# Start Chromium full-screen on the Pi's touchscreen. Safe to run twice (lock file).
# Desktop OS: launched by autostart. Lite OS: launched inside `cage` (see install.sh).
exec 9>/tmp/desk-assistant-kiosk.lock
flock -n 9 || exit 0
PORT="${PORT:-5000}"
for _ in $(seq 1 60); do
  curl -fs "http://127.0.0.1:${PORT}/api/state" >/dev/null && break
  sleep 1
done
# chimes (countdown end) may play without a tap: --autoplay-policy. Speaker routing: deploy/setup_audio.sh
# an update must show up on the next start: drop Chromium's cached copy of our own files
rm -rf "$HOME/.config/desk-assistant-chromium/Default/Cache" "$HOME/.config/desk-assistant-chromium/Default/Code Cache" 2>/dev/null
BROWSER="$(command -v chromium || command -v chromium-browser)"
EXTRA=()
[ -n "${WAYLAND_DISPLAY:-}" ] && EXTRA+=(--ozone-platform=wayland)
exec "$BROWSER" --kiosk --noerrdialogs --disable-infobars --disable-translate --disable-pinch \
  --overscroll-history-navigation=0 --check-for-update-interval=31536000 --password-store=basic \
  --autoplay-policy=no-user-gesture-required \
  --user-data-dir="$HOME/.config/desk-assistant-chromium" "${EXTRA[@]}" \
  "http://127.0.0.1:${PORT}/?kiosk=1" 2>>/tmp/desk-assistant-kiosk.log
