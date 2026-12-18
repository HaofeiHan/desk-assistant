#!/usr/bin/env bash
# Send sound to the touchscreen's speaker over HDMI and test it.
# Usage: bash deploy/setup_audio.sh [vc4hdmi0|vc4hdmi1]   (the card that worked with speaker-test)
set -euo pipefail
CARD="${1:-vc4hdmi0}"
echo "== Audio cards"
aplay -l || true
if ! aplay -l 2>/dev/null | grep -q "$CARD"; then
  echo "Card '$CARD' not found. Try: bash deploy/setup_audio.sh vc4hdmi1"; exit 1
fi

# Default ALSA device for this user (Chromium falls back to ALSA when no PulseAudio/PipeWire runs)
if [ -f "$HOME/.asoundrc" ] && ! grep -q "desk-assistant" "$HOME/.asoundrc"; then
  cp "$HOME/.asoundrc" "$HOME/.asoundrc.bak"; echo "Saved old ~/.asoundrc as ~/.asoundrc.bak"
fi
cat > "$HOME/.asoundrc" <<CONF
# desk-assistant: default sound output = HDMI speaker ($CARD)
pcm.!default { type plug; slave.pcm "hw:CARD=$CARD,DEV=0"; }
ctl.!default { type hw; card $CARD; }
CONF
echo "== Wrote ~/.asoundrc -> $CARD"

if pgrep -u "$USER" -x pipewire >/dev/null 2>&1 || pgrep -u "$USER" -x pulseaudio >/dev/null 2>&1; then
  echo "NOTE: a sound server (PipeWire/PulseAudio) is running. If the chime is silent,"
  echo "      pick the HDMI output with:  wpctl status   then   wpctl set-default <id>"
fi

echo "== Test tone through the default device (1 short beep per channel)"
speaker-test -D default -c 2 -t sine -f 660 -l 1 >/dev/null 2>&1 && echo "Played. Did you hear it?" || echo "Test failed."
echo "Now reboot so the kiosk restarts with sound:  sudo reboot"
echo "Then open Device > Test chime on the screen."
