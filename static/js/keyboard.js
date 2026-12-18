// On-screen keyboard for the touch kiosk: English (default) / symbols / Chinese pinyin. Fully offline.
// Shown when a text field gets focus (kiosk, touch screens, or ?osk=1). It works on whichever
// <input>/<textarea> is focused, so the pages need no changes: Enter is sent as a real keydown event.
// Pinyin candidates come from static/data/pinyin.json (built by tools/build_pinyin.py, loaded on first use).
import { esc, toast } from './util.js';

const ROW1 = 'qwertyuiop'.split(''), ROW2 = 'asdfghjkl'.split(''), ROW3 = 'zxcvbnm'.split('');
const SYM1 = '1234567890'.split('');
const SYM2_ZH = ['，', '。', '？', '！', '、', '：', '；', '“', '”', '…'];
const SYM2_EN = [',', '.', '?', '!', "'", '"', ';', ':', '&', '+'];
const SYM3 = '@_-/#%*=$~'.split('');
const TEXT_TYPES = new Set(['', 'text', 'search', 'url', 'email', 'tel', 'password', 'number']);
const MAX_BUF = 24, MAX_CANDS = 40;

const st = { zh: false, layer: 'abc', shift: 0, shiftAt: 0, buf: '', cands: [], el: null };
let DICT = null, loading = null, osk, bar, rows, stage, enabled = false, repeatT = null;

const isText = (el) => el && ((el.tagName === 'INPUT' && TEXT_TYPES.has((el.type || '').toLowerCase())) || el.tagName === 'TEXTAREA');
const target = () => (st.el && document.contains(st.el) ? st.el : null);

// ---------------------------------------------------------------- dictionary
function loadDict() {
  if (DICT) return Promise.resolve(DICT);
  if (!loading) {
    loading = fetch('/static/data/pinyin.json').then((r) => { if (!r.ok) throw new Error('HTTP ' + r.status); return r.json(); })
      .then((d) => { DICT = d; return d; })
      .catch((e) => { loading = null; throw e; });
  }
  return loading;
}
function lookup(buf) { // longest pinyin prefix first; each candidate remembers how many letters it consumes
  const out = [], seen = new Set();
  for (let l = buf.length; l >= 1 && out.length < MAX_CANDS; l--) {
    const v = DICT[buf.slice(0, l)];
    if (!v) continue;
    for (const t of v.split(',')) {
      if (seen.has(t)) continue;
      seen.add(t); out.push({ t, n: l });
      if (out.length >= MAX_CANDS) break;
    }
  }
  return out;
}
function recompute() { st.cands = st.buf && DICT ? lookup(st.buf) : []; }

// ---------------------------------------------------------------- editing the focused field
function ensureFocus() {
  const el = target();
  if (!el || document.activeElement === el) return el;
  let s = null, e = null;
  try { s = el.selectionStart; e = el.selectionEnd; } catch (x) { /* number inputs */ }
  el.focus({ preventScroll: true });
  try { if (s != null) el.setSelectionRange(s, e); } catch (x) { /* ignore */ }
  return el;
}
function fire(el) { el.dispatchEvent(new Event('input', { bubbles: true })); }

function insert(text) {
  const el = ensureFocus();
  if (!el || !text) return;
  const max = el.maxLength > 0 ? el.maxLength : Infinity;
  let s = null, e = null;
  try { s = el.selectionStart; e = el.selectionEnd; } catch (x) { /* ignore */ }
  if (s == null) {
    if (el.value.length + text.length <= max) el.value += text;
  } else {
    const room = max - (el.value.length - (e - s));
    if (room <= 0) return;
    el.setRangeText(text.slice(0, room), s, e, 'end');
  }
  fire(el);
}
function backspace() {
  if (st.buf) { st.buf = st.buf.slice(0, -1); recompute(); drawBar(); return; }
  const el = ensureFocus();
  if (!el) return;
  let s = null, e = null;
  try { s = el.selectionStart; e = el.selectionEnd; } catch (x) { /* ignore */ }
  if (s == null) el.value = el.value.slice(0, -1);
  else if (s !== e) el.setRangeText('', s, e, 'end');
  else if (s > 0) {
    const c = el.value.charCodeAt(s - 1), n = (c >= 0xdc00 && c <= 0xdfff && s > 1) ? 2 : 1;
    el.setRangeText('', s - n, s, 'end');
  }
  fire(el); drawBar();
}

// ---------------------------------------------------------------- pinyin composing
function pick(i) {
  const c = st.cands[i];
  if (!c) return;
  insert(c.t);
  st.buf = st.buf.slice(c.n);
  recompute(); drawBar();
}
function commitAll() { // commit whatever is being composed (first candidate each time, raw letters if none)
  for (let guard = 0; st.buf && guard < MAX_BUF; guard++) {
    if (st.cands.length) { const c = st.cands[0]; insert(c.t); st.buf = st.buf.slice(c.n); recompute(); }
    else { insert(st.buf); st.buf = ''; st.cands = []; }
  }
}
function commitRaw() { const b = st.buf; st.buf = ''; st.cands = []; insert(b); drawBar(); }

// ---------------------------------------------------------------- key presses
function press(b) {
  const k = b.dataset.k, c = b.dataset.c;
  if (k === 'l') { // letter
    if (st.zh) {
      if (st.buf.length < MAX_BUF) { st.buf += c; recompute(); drawBar(); }
    } else {
      insert(st.shift ? c.toUpperCase() : c);
      if (st.shift === 1) { st.shift = 0; drawKeys(); }
      drawBar();
    }
  } else if (k === 'c') { commitAll(); insert(c); drawBar(); } // symbol / punctuation
  else if (k === 'p') { commitAll(); insert(st.zh ? c : c === '，' ? ',' : '.'); drawBar(); }
  else if (k === 'bs') backspace();
  else if (k === 'sp') { if (st.buf) { if (st.cands.length) pick(0); else commitRaw(); } else { insert(' '); drawBar(); } }
  else if (k === 'enter') enter();
  else if (k === 'hide') hide(true);
  else if (k === 'shift') {
    if (st.zh) return;
    const now = Date.now();
    st.shift = st.shift === 0 ? 1 : st.shift === 1 && now - st.shiftAt < 450 ? 2 : 0;
    st.shiftAt = now; drawKeys();
  } else if (k === 'sym') { commitAll(); st.layer = 'sym'; drawKeys(); drawBar(); }
  else if (k === 'abc') { st.layer = 'abc'; drawKeys(); }
  else if (k === 'lang') {
    commitAll();
    if (st.zh) { st.zh = false; drawKeys(); drawBar(); return; }
    loadDict().then(() => { st.zh = true; st.shift = 0; drawKeys(); drawBar(); })
      .catch(() => toast('Pinyin dictionary did not load'));
  }
}
function enter() {
  if (st.buf) { commitRaw(); return; } // composing: Enter commits the letters as typed
  const el = target();
  if (!el) { hide(false); return; }
  if (el.tagName === 'TEXTAREA') { insert('\n'); drawBar(); return; }
  ensureFocus();
  for (const type of ['keydown', 'keyup']) {
    el.dispatchEvent(new KeyboardEvent(type, { key: 'Enter', code: 'Enter', keyCode: 13, which: 13, bubbles: true, cancelable: true }));
  }
  hide(true);
}

// ---------------------------------------------------------------- drawing
const key = (k, label, cls = '', flex = 1, c = '') =>
  `<button type="button" class="osk-k ${cls}" data-k="${k}"${c ? ` data-c="${esc(c)}"` : ''} style="flex:${flex}">${label}</button>`;
const spacer = (f) => `<span style="flex:${f}"></span>`;

function drawKeys() {
  const up = !st.zh && st.shift > 0;
  const letter = (ch) => key('l', up ? ch.toUpperCase() : ch, '', 1, ch);
  const enterLbl = 'Enter ↵', hideK = key('hide', 'Hide', 'fn', 1.1);
  let h;
  if (st.layer === 'sym') {
    h = `<div class="osk-row">${SYM1.map((c) => key('c', esc(c), '', 1, c)).join('')}</div>
      <div class="osk-row">${(st.zh ? SYM2_ZH : SYM2_EN).map((c) => key('c', esc(c), '', 1, c)).join('')}</div>
      <div class="osk-row">${SYM3.map((c) => key('c', esc(c), '', 1, c)).join('')}</div>
      <div class="osk-row">${key('abc', 'ABC', 'fn', 1.5)}${key('c', '(', '', 1, '(')}${key('c', ')', '', 1, ')')}${key('sp', 'space', 'fn', 4)}${key('bs', '⌫', 'fn', 1.5)}${key('enter', enterLbl, 'acc', 1.7)}${hideK}</div>`;
  } else {
    const shiftCls = 'fn' + (st.zh ? ' dis' : st.shift === 2 ? ' on lock' : st.shift === 1 ? ' on' : '');
    h = `<div class="osk-row">${ROW1.map(letter).join('')}</div>
      <div class="osk-row">${spacer(0.5)}${ROW2.map(letter).join('')}${spacer(0.5)}</div>
      <div class="osk-row">${key('shift', st.shift === 2 ? '⇪' : '⇧', shiftCls, 1.5)}${ROW3.map(letter).join('')}${key('bs', '⌫', 'fn', 1.5)}</div>
      <div class="osk-row">${key('sym', '123', 'fn', 1.4)}${key('lang', st.zh ? '中' : 'EN', 'fn lang', 1.1)}${key('p', st.zh ? '，' : ',', '', 1, '，')}${key('sp', 'space', 'fn', 4.2)}${key('p', st.zh ? '。' : '.', '', 1, '。')}${key('enter', enterLbl, 'acc', 1.7)}${hideK}</div>`;
  }
  rows.innerHTML = h;
}

function drawBar() {
  if (st.buf) {
    const c = st.cands.map((x, i) => `<button type="button" class="osk-cand" data-i="${i}">${esc(x.t)}</button>`).join('');
    bar.className = 'osk-bar comp';
    bar.innerHTML = `<span class="osk-pin">${esc(st.buf)}</span><div class="osk-cands">${c || (DICT ? '<span class="osk-ph">No match. Tap ⌫ to back up.</span>' : '<span class="osk-ph">Loading dictionary…</span>')}</div>`;
    return;
  }
  const el = target();
  bar.className = 'osk-bar';
  if (!el) { bar.innerHTML = ''; return; }
  const v = el.value;
  let s = v.length, e = v.length;
  try { if (el.selectionStart != null) { s = el.selectionStart; e = el.selectionEnd; } } catch (x) { /* ignore */ }
  if (!v) { bar.innerHTML = `<i class="osk-caret"></i><span class="osk-ph">${esc(el.placeholder || '')}</span>`; return; }
  bar.innerHTML = `<span class="osk-tx">${s > 38 ? '…' : ''}${esc(v.slice(Math.max(0, s - 38), s))}</span><i class="osk-caret"></i><span class="osk-tx">${esc(v.slice(e, e + 24))}</span>`;
}

// ---------------------------------------------------------------- show / hide
function show() {
  if (!osk.hidden) { drawBar(); return; }
  osk.hidden = false; stage.classList.add('osk-on');
  st.buf = ''; st.cands = []; st.layer = 'abc'; st.shift = 0;
  if (st.zh && !DICT) loadDict().then(() => { recompute(); drawBar(); }).catch(() => { st.zh = false; drawKeys(); toast('Pinyin dictionary did not load'); });
  drawKeys(); drawBar();
}
let swallowUntil = 0; // after the keyboard closes under a finger, eat the click that would land on the page below
function hide(blur) {
  if (osk && !osk.hidden) swallowUntil = Date.now() + 500;
  const el = target();
  st.buf = ''; st.cands = [];
  clearRepeat();
  osk.hidden = true; stage.classList.remove('osk-on');
  if (blur && el && document.activeElement === el) el.blur();
  st.el = null;
}

// ---------------------------------------------------------------- backspace auto-repeat
function clearRepeat() { clearTimeout(repeatT); clearInterval(repeatT); repeatT = null; }

export function initKeyboard(stageEl, params) {
  stage = stageEl;
  const coarse = matchMedia('(pointer: coarse)').matches;
  enabled = params.get('osk') === '0' ? false : (params.has('kiosk') || params.get('osk') === '1' || coarse);
  if (!enabled) return;

  osk = document.createElement('div'); osk.id = 'osk'; osk.hidden = true;
  osk.innerHTML = '<div class="osk-bar"></div><div class="osk-rows"></div>';
  stage.appendChild(osk);
  bar = osk.firstElementChild; rows = osk.lastElementChild;

  // never let a tap on the keyboard steal focus from the text field
  osk.addEventListener('mousedown', (e) => e.preventDefault());
  rows.addEventListener('pointerdown', (e) => {
    const b = e.target.closest('.osk-k');
    if (!b || b.classList.contains('dis')) { e.preventDefault(); return; }
    e.preventDefault();
    b.classList.add('down'); setTimeout(() => b.classList.remove('down'), 90);
    press(b);
    if (b.dataset.k === 'bs') {
      clearRepeat();
      repeatT = setTimeout(() => { repeatT = setInterval(backspace, 70); }, 420);
    }
  });
  bar.addEventListener('click', (e) => {
    const c = e.target.closest('.osk-cand');
    if (c) pick(+c.dataset.i);
  });
  ['pointerup', 'pointercancel'].forEach((t) => addEventListener(t, clearRepeat, true));
  addEventListener('click', (e) => {
    if (Date.now() < swallowUntil && !(osk.contains(e.target))) { e.stopPropagation(); e.preventDefault(); swallowUntil = 0; }
  }, true);

  document.addEventListener('focusin', (e) => {
    if (!isText(e.target)) return;
    if (st.el !== e.target) { st.buf = ''; st.cands = []; }
    st.el = e.target;
    e.target.setAttribute('inputmode', 'none'); // no system keyboard on top of ours
    show();
  });
  document.addEventListener('focusout', () => {
    setTimeout(() => { if (!osk.hidden && !isText(document.activeElement)) hide(false); }, 80);
  });
  addEventListener('hashchange', () => { if (!osk.hidden) hide(true); });
  // a real keyboard was plugged in and used: give the screen back
  addEventListener('keydown', (e) => {
    if (e.isTrusted && !osk.hidden && (e.key.length === 1 || e.key === 'Backspace')) hide(false);
  }, true);
  // keep the mirror line current when the field changes some other way (e.g. a quick-fill button)
  document.addEventListener('input', () => { if (!osk.hidden && !st.buf) drawBar(); });
}
