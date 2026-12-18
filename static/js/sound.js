// Short chimes made with WebAudio (no audio files, nothing to license, works offline).
// Played through the screen's HDMI speaker on the Pi. Muted when the Device page switch is off.
import { S } from './util.js';

let ctx = null;
function ac() {
  if (!ctx) {
    const C = window.AudioContext || window.webkitAudioContext;
    if (!C) return null;
    try { ctx = new C(); } catch (e) { return null; }
  }
  if (ctx.state === 'suspended') ctx.resume().catch(() => {});
  return ctx;
}

// browsers only allow sound after a tap; the kiosk also starts Chromium with an autoplay flag
export function unlockAudio() { ac(); }

function bell(c, freq, at, dur, vol) {
  // a soft bell: sine + quieter octave, fast attack, exponential fade
  for (const [mult, v] of [[1, vol], [2, vol * 0.25], [3, vol * 0.08]]) {
    const o = c.createOscillator(), g = c.createGain();
    o.type = 'sine'; o.frequency.value = freq * mult;
    g.gain.setValueAtTime(0.0001, at);
    g.gain.exponentialRampToValueAtTime(v, at + 0.012);
    g.gain.exponentialRampToValueAtTime(0.0001, at + dur);
    o.connect(g).connect(c.destination);
    o.start(at); o.stop(at + dur + 0.05);
  }
}

const SOUNDS = {
  // task finished: quick rising "ding-dong"
  done: (c, t) => { bell(c, 880, t, 0.35, 0.28); bell(c, 1318.5, t + 0.13, 0.7, 0.28); },
  // countdown over: three gentle two-note chimes
  timeup: (c, t) => { for (let i = 0; i < 3; i++) { bell(c, 784, t + i * 0.6, 0.5, 0.3); bell(c, 1046.5, t + i * 0.6 + 0.2, 0.8, 0.3); } },
};

export function play(kind, { force = false } = {}) {
  if (!force && S.state && S.state.sound === false) return false;
  const c = ac(), f = SOUNDS[kind];
  if (!c || !f) return false;
  f(c, c.currentTime + 0.03);
  return true;
}
