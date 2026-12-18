// Shared helpers: DOM, API, formatting, icons, toast, modal. No external assets (works offline).
export const $ = (s, r = document) => r.querySelector(s);
export const $$ = (s, r = document) => [...r.querySelectorAll(s)];
export const esc = (s) => String(s ?? '').replace(/[&<>"']/g,
  (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

export const S = { state: null, layout: safeGet('layout') || 'room' };

function safeGet(k) { try { return localStorage.getItem(k); } catch (e) { return null; } }
export function safeSet(k, v) { try { localStorage.setItem(k, v); } catch (e) { /* ignore */ } }

export async function api(path, method = 'GET', body) {
  const opt = { method, headers: {} };
  if (body !== undefined) { opt.headers['Content-Type'] = 'application/json'; opt.body = JSON.stringify(body); }
  const q = new URLSearchParams(location.search).get('token');
  if (q) opt.headers['X-Token'] = q;
  const r = await fetch('/api' + path, opt);
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(data.error || ('HTTP ' + r.status));
  return data;
}

export function fmtDur(m) {
  m = Math.round(m);
  if (m < 60) return m + ' min';
  const h = Math.floor(m / 60), r = m % 60;
  return r ? `${h} h ${r} min` : `${h} h`;
}
export function mmss(sec) {
  sec = Math.max(0, Math.floor(sec));
  const h = Math.floor(sec / 3600), m = Math.floor((sec % 3600) / 60), s = sec % 60;
  const p = (n) => String(n).padStart(2, '0');
  return h ? `${h}:${p(m)}:${p(s)}` : `${p(m)}:${p(s)}`;
}
export const WD = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];
export const MON = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
export const ymd = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
export function parseISO(s) { return new Date(s.replace(' ', 'T')); }
export const hhmm = (d) => String(d.getHours()).padStart(2, '0') + ':' + String(d.getMinutes()).padStart(2, '0');

const ICONS = {
  back: 'M15 5l-7 7 7 7', check: 'M5 12.5l4.5 4.5L19 7', plus: 'M12 5v14M5 12h14', close: 'M6 6l12 12M18 6L6 18',
  play: 'M8 5.5v13l11-6.5z', pause: 'M9 5v14M15 5v14', trash: 'M5 7h14M10 7V5h4v2M7 7l1 12h8l1-12',
  send: 'M4 12l16-8-6 16-3-7z', sparkle: 'M12 3l2.2 6.3L20.5 11.5l-6.3 2.2L12 20l-2.2-6.3L3.5 11.5l6.3-2.2z',
  calendar: 'M5 6h14v13H5zM5 10.5h14M9 4v4M15 4v4', list: 'M9 7h10M9 12h10M9 17h10M5 7h.01M5 12h.01M5 17h.01',
  book: 'M6 4h11a1 1 0 011 1v14H7a1 1 0 01-1-1zM6 17h12', cpu: 'M8 8h8v8H8zM10 4v4M14 4v4M10 16v4M14 16v4M4 10h4M4 14h4M16 10h4M16 14h4',
  edit: 'M5 19l1-4 9-9 3 3-9 9zM14 7l3 3', wifi: 'M4 10a12 12 0 0116 0M7 13.5a8 8 0 0110 0M10 17a4 4 0 014 0',
  grid: 'M4 4h7v7H4zM13 4h7v7h-7zM4 13h7v7H4zM13 13h7v7h-7z', room: 'M3 20h18M5 20V9l7-5 7 5v11M10 20v-6h4v6',
  split: 'M5 12h14M5 12l3-3M5 12l3 3M19 12l-3-3M19 12l-3 3', minus: 'M5 12h14', left: 'M15 5l-7 7 7 7', right: 'M9 5l7 7-7 7',
};
export function icon(name, size = 22) {
  return `<svg class="ic" width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${ICONS[name] || ''}"/></svg>`;
}

let toastTimer;
export function toast(msg, ms = 2600) {
  const t = $('#toast');
  t.textContent = msg; t.hidden = false; t.classList.add('show');
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { t.classList.remove('show'); t.hidden = true; }, ms);
}

// While a (possibly slow, local) model works: a toast that stays until done() is called.
let busyN = 0;
export function busy(what) {
  const local = S.state && S.state.mode && S.state.mode.local;
  busyN++;
  toast(`${what} (${local ? 'local model on the Pi' : 'thinking'})…`, 600000);
  return () => { if (--busyN <= 0) { busyN = 0; clearTimeout(toastTimer); const t = $('#toast'); t.classList.remove('show'); t.hidden = true; } };
}

// Modal: returns a promise resolving to the chosen action's value (or null if dismissed).
export function modal({ title, body = '', actions = [{ label: 'OK', value: true, primary: true }], chips = null }) {
  return new Promise((resolve) => {
    const m = $('#modal');
    const chipHtml = chips ? `<div class="chips big">${chips.map((c) => `<button class="chip-btn" data-v="${esc(c.value)}">${esc(c.label)}</button>`).join('')}</div>` : '';
    m.innerHTML = `<div class="modal-card"><h3>${esc(title)}</h3><div class="modal-body">${body}</div>${chipHtml}
      <div class="modal-actions">${actions.map((a, i) => `<button class="btn ${a.primary ? 'primary' : ''} ${a.danger ? 'danger' : ''}" data-i="${i}">${esc(a.label)}</button>`).join('')}</div></div>`;
    m.hidden = false;
    const done = (v) => { m.hidden = true; m.innerHTML = ''; resolve(v); };
    m.onclick = (e) => {
      const b = e.target.closest('button');
      if (b && b.dataset.i !== undefined) return done(actions[+b.dataset.i].value);
      if (b && b.dataset.v !== undefined) return done(b.dataset.v);
      if (e.target === m) done(null);
    };
  });
}
export const confirmBox = (title, body, okLabel = 'OK', danger = false) =>
  modal({ title, body, actions: [{ label: 'Cancel', value: false }, { label: okLabel, value: true, primary: !danger, danger }] });

export function debounce(fn, ms) { let t; return (...a) => { clearTimeout(t); t = setTimeout(() => fn(...a), ms); }; }
