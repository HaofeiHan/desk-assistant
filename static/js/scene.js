// Home screen: hand-drawn room (layered PNGs + live SVG overlays) and plain tile grid (fallback).
// Room art: static/img (built by tools/build_room.py from ChatGPT-generated drawings, see README).
// The SVG viewBox is the source drawing's pixel space ("-86 0 1844 900"), shown at 1024x500.
import { esc, icon, parseISO, hhmm, fmtDur, mmss, S, WD, MON, ymd } from './util.js';

let stateAt = Date.now(); // when the last /api/state arrived, so the timer can count between polls
const runElapsed = (run) => run.elapsed_sec + (Date.now() - stateAt) / 1000;
const cdLeft = (cd) => cd.remaining_sec - (Date.now() - stateAt) / 1000;
const cdText = (sec) => (sec < 0 ? '+' + mmss(-sec) : mmss(Math.ceil(sec)));
// what the desk clock shows: countdown > count-up timer > time of day
function deskClock(st, now) {
  const cd = st && st.countdown, run = st && st.running_task;
  if (cd) { const l = cdLeft(cd); return { text: cdText(l), color: l < 0 ? '#ff8a6a' : '#ffc35c', mode: 'cd' }; }
  if (run) return { text: mmss(runElapsed(run)), color: '#8ff0b0', mode: 'up' };
  return { text: hhmm(now), color: '#ffc35c', mode: 'clock' };
}

const DEBUG_HOUR = (() => { const h = new URLSearchParams(location.search).get('hour'); return h === null ? null : +h; })();
const nowDate = () => { const d = new Date(); if (DEBUG_HOUR !== null) d.setHours(DEBUG_HOUR); return d; };
// rough text width for the handwriting font (Latin ~0.44em, CJK 1em)
const tw = (s, fs, k = 0.44) => [...String(s)].reduce((w, c) => w + (c.charCodeAt(0) > 255 ? 1 : k) * fs, 0);
const trunc = (s, n) => { s = String(s || ''); return [...s].length > n ? [...s].slice(0, n - 1).join('') + '…' : s; };

const INK = '#2b2320', IMG = '/static/img/';
const CLOCK = [540, 180];

function skyFor(h) {
  if (h >= 5 && h < 8) return { a: '#5a5f9e', b: '#f7b27a', stars: false, body: 'sun', y: 290 };
  if (h >= 8 && h < 17) return { a: '#7fc4f2', b: '#d8f0ff', stars: false, body: 'sun', y: 150, clouds: true };
  if (h >= 17 && h < 20) return { a: '#4b3d86', b: '#f5996a', stars: false, body: 'sun', y: 300 };
  if (h >= 20 && h < 23) return { a: '#18205a', b: '#34408a', stars: true, body: 'moon', y: 170 };
  return { a: '#0b1035', b: '#1c2660', stars: true, body: 'moon', y: 150 };
}
const dayWall = (h) => h >= 7 && h < 19;
const STARS = [[130, 110], [205, 190], [350, 100], [372, 230], [150, 300], [330, 330], [270, 360], [215, 260], [385, 140], [120, 220]];

function sky(sk) {
  const body = sk.body === 'sun'
    ? `<circle cx="318" cy="${sk.y}" r="40" fill="#ffd45e" stroke="${INK}" stroke-width="5"/>`
    : `<circle cx="318" cy="${sk.y}" r="36" fill="#f7f1d2" stroke="${INK}" stroke-width="5"/><circle cx="306" cy="${sk.y - 9}" r="6" fill="#ddd5b0"/><circle cx="330" cy="${sk.y + 12}" r="8" fill="#ddd5b0"/>`;
  const cloud = (x, y, s) => `<g transform="translate(${x},${y}) scale(${s})" fill="#fff" stroke="${INK}" stroke-width="4"><path d="M-46 14a20 20 0 0 1 10-30a26 26 0 0 1 46-8a20 20 0 0 1 30 14a16 16 0 0 1 4 24z"/></g>`;
  return `<rect x="92" y="66" width="316" height="334" fill="url(#sky)"/>
    ${sk.stars ? STARS.map(([x, y], i) => `<circle cx="${x}" cy="${y}" r="${i % 3 ? 2.6 : 3.6}" fill="#fff" opacity=".9"/>`).join('') : ''}
    ${body}${sk.clouds ? cloud(170, 250, 1) + cloud(330, 330, 0.8) : ''}`;
}

function pill(cx, cy, name, sub = '', subMax = 220) {
  const fs = 30, sfs = 23, h = 54;
  if (sub && tw(sub, sfs) > subMax) { // shorten by width, so CJK titles do not run into the next label
    let t = String(sub); while (t && tw(t + '…', sfs) > subMax) t = [...t].slice(0, -1).join('');
    sub = t + '…';
  }
  const w = Math.max(150, Math.round(tw(name, fs) + (sub ? tw(sub, sfs) + 14 : 0) + 48));
  return `<g class="pill" transform="translate(${Math.round(cx - w / 2)},${cy - h / 2})"><rect width="${w}" height="${h}" rx="${h / 2}"/>
    <text x="24" y="37" font-size="${fs}">${esc(name)}${sub ? `<tspan class="sub" dx="14" font-size="${sfs}">${esc(sub)}</tspan>` : ''}</text></g>`;
}
function evTime(ev, now) {
  const s = parseISO(ev.start), t0 = new Date(now.getFullYear(), now.getMonth(), now.getDate());
  const diff = Math.round((new Date(s.getFullYear(), s.getMonth(), s.getDate()) - t0) / 864e5);
  if (ev.all_day) return diff <= 0 ? 'All day' : diff === 1 ? 'Tomorrow' : `${MON[s.getMonth()]} ${s.getDate()}`;
  return diff <= 0 ? hhmm(s) : diff === 1 ? 'Tmrw ' + hhmm(s) : `${WD[(s.getDay() + 6) % 7]} ${hhmm(s)}`;
}
function evSub(ev) {
  if (!ev) return '';
  if (ev.minutes <= 0) return 'now';
  return ev.minutes < 1440 ? 'in ' + fmtDur(ev.minutes) : '';
}


function wrapLines(text, w, fs, maxLines = 2) {
  // greedy wrap: spaces for Latin, anywhere for CJK; ellipsis on the last line
  const toks = String(text).match(/[⺀-￿]|[^\s⺀-￿]+|\s+/g) || [];
  const lines = [''];
  let cut = false;
  for (const tk of toks) {
    const li = lines.length - 1, cand = lines[li] + tk;
    if (tw(cand.trimEnd(), fs) <= w) { lines[li] = cand; continue; }
    if (/^\s+$/.test(tk)) { if (lines.length === maxLines) { cut = true; break; } lines.push(''); continue; }
    if (!lines[li].trim()) { // a single long word: break it
      let k = 0; while (k < tk.length && tw(tk.slice(0, k + 1), fs) <= w) k++;
      lines[li] = tk.slice(0, Math.max(1, k));
      if (lines.length === maxLines) { cut = true; break; }
      lines.push(tk.slice(Math.max(1, k))); continue;
    }
    if (lines.length === maxLines) { cut = true; break; }
    lines.push(tk);
  }
  const out = lines.map((l) => l.trim()).filter((l, i) => l || i === 0);
  const last = out.length - 1;
  if (cut || tw(out[last], fs) > w) { let l = out[last]; while (l && tw(l + '…', fs) > w) l = l.slice(0, -1); out[last] = l.trimEnd() + '…'; }
  return out;
}

// sticky notes: colour and tilt come from the task id, so a note keeps its look between refreshes
const NOTES = { green: [233, 240], pink: [240, 209], blue: [240, 195], yellow: [240, 202] };
const NOTE_KEYS = Object.keys(NOTES);
const hashId = (v) => [...String(v)].reduce((h, c) => (h * 31 + c.charCodeAt(0)) >>> 0, 7);
const SLOTS = [[1170, 92], [1392, 96], [1176, 236], [1386, 232]];

function stickyNote(t, i) {
  const hsh = hashId(t.id != null ? t.id : t.title), key = t.color || NOTE_KEYS[hsh % 4];
  const [iw, ih] = NOTES[key], H = 146, W = Math.round(iw * H / ih), [cx, y] = SLOTS[i];
  const x = cx - W / 2, rot = ((hsh >> 3) % 7) - 3;
  const fs = 30, lines = wrapLines(t.title, W * 0.72, fs, 2);
  const ty = y + H * (lines.length > 1 ? 0.5 : 0.6);
  return `<g transform="rotate(${rot} ${cx} ${y + H / 2})">
    <image href="${IMG}note_${key}.png" x="${x}" y="${y}" width="${W}" height="${H}"/>
    ${lines.map((l, k) => `<text x="${cx}" y="${ty + k * 34}" font-size="${fs}" text-anchor="middle" fill="${INK}">${esc(l)}</text>`).join('')}
    ${t.running ? `<circle cx="${x + W - 26}" cy="${y + H * 0.3}" r="11" fill="#3fbf7f" stroke="${INK}" stroke-width="3" class="glow"/>` : ''}</g>`;
}

function calendar(now, ev, days) {
  // the drawing's paper is blank: header text, 7-column month grid and next-event strip are live
  const X = 672, W = 322, y0 = now.getFullYear(), m0 = now.getMonth();
  const first = (new Date(y0, m0, 1).getDay() + 6) % 7, nd = new Date(y0, m0 + 1, 0).getDate();
  const rows = Math.ceil((first + nd) / 7), cw = W / 7, ch = rows > 5 ? 23 : 27, gy = 196;
  const has = new Set(days || []);
  let cells = '';
  for (let d = 1; d <= nd; d++) {
    const k = first + d - 1, cx = X + (k % 7) * cw + cw / 2, cy = gy + Math.floor(k / 7) * ch;
    const today = d === now.getDate(), mark = has.has(ymd(new Date(y0, m0, d)));
    cells += (today ? `<ellipse cx="${cx}" cy="${cy - 7}" rx="20" ry="15" fill="none" stroke="#e0503f" stroke-width="4" transform="rotate(-8 ${cx} ${cy - 7})"/>` : '') +
      `<text x="${cx}" y="${cy}" font-size="22" text-anchor="middle" fill="${today ? '#c0392b' : k % 7 > 4 ? '#b0545a' : '#3a2c26'}">${d}</text>` +
      (mark && !today ? `<circle cx="${cx + 13}" cy="${cy - 16}" r="4" fill="#e0503f"/>` : '');
  }
  const sy = gy + (rows - 1) * ch + 36; // next-event strip sits just under the grid, above the Schedule pill
  const tm = ev ? evTime(ev, now) : '', room = Math.max(4, Math.floor((W - 30 - tw(tm, 26)) / (0.44 * 24)));
  const strip = ev ? `<text x="${X + 10}" y="${sy}" font-size="26" fill="#c0392b">${esc(tm)}</text>
      <text x="${X + W - 10}" y="${sy}" font-size="24" text-anchor="end" fill="#3a2c26">${esc(trunc(ev.title, room))}</text>`
    : `<text x="${X + W / 2}" y="${sy}" font-size="24" text-anchor="middle" fill="#9a8a80">No events</text>`;
  return `<text x="833" y="127" font-size="38" text-anchor="middle" fill="#fff" letter-spacing="2">${MON[m0].toUpperCase()} ${y0}</text>
    ${['M', 'T', 'W', 'T', 'F', 'S', 'S'].map((c, i) => `<text x="${X + i * cw + cw / 2}" y="168" font-size="20" text-anchor="middle" fill="#9a8a80">${c}</text>`).join('')}
    ${cells}
    <path d="M${X + 8} ${sy - 26}Q${X + W / 2} ${sy - 30} ${X + W - 8} ${sy - 25}" stroke="#d9c7ae" stroke-width="2.5" fill="none"/>
    ${strip}`;
}

function hands(now) {
  const m = now.getMinutes(), h = (now.getHours() % 12) + m / 60;
  return { h: Math.round(h * 30), m: Math.round(m * 6) };
}
const handT = (deg) => `rotate(${deg} ${CLOCK[0]} ${CLOCK[1]})`;
function clockHands(now) {
  const hd = hands(now), [cx, cy] = CLOCK;
  const hand = (id, len, deg) => `<g id="${id}" transform="${handT(deg)}" stroke-linecap="round">
    <line x1="${cx}" y1="${cy}" x2="${cx}" y2="${cy - len}" stroke="${INK}" stroke-width="15"/>
    <line x1="${cx}" y1="${cy}" x2="${cx}" y2="${cy - len}" stroke="#f39a2b" stroke-width="8"/></g>`;
  return hand('hand-h', 30, hd.h) + hand('hand-m', 46, hd.m) +
    `<circle cx="${cx}" cy="${cy}" r="11" fill="#f39a2b" stroke="${INK}" stroke-width="4"/>`;
}

export function sceneSvg(st) {
  const now = nowDate(), hr = now.getHours(), sk = skyFor(hr), night = !dayWall(hr);
  const ev = st.next_event, nudge = st.nudge, dev = st.device || {}, run = st.running_task, dc = deskClock(st, now);
  const tops = (st.top_tasks || []).slice(0, 4);
  const notes = tops.length ? tops.map(stickyNote).join('')
    : stickyNote({ id: 'empty', title: 'No tasks', color: 'yellow' }, 0).replace('</g>', '') +
      `<text x="1170" y="${92 + 146 * 0.6 + 34}" font-size="26" text-anchor="middle" fill="#6a5a50">Tap to add</text></g>`;
  return `<svg viewBox="-86 0 1844 900" xmlns="http://www.w3.org/2000/svg" role="group" aria-label="Desk room" class="room">
<defs>
  <linearGradient id="sky" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="${sk.a}"/><stop offset="1" stop-color="${sk.b}"/></linearGradient>
  <radialGradient id="lampglow"><stop offset="0" stop-color="#ffd27a" stop-opacity=".55"/><stop offset="1" stop-color="#ffd27a" stop-opacity="0"/></radialGradient>
</defs>
<image href="${IMG}wall_${night ? 'night' : 'day'}.png" x="-86" y="0" width="1844" height="900"/>
${sky(sk)}
${nudge ? `<circle class="glow" cx="590" cy="470" r="${night ? 300 : 240}" fill="url(#lampglow)" pointer-events="none"/>` : ''}
<image href="${IMG}room.png" x="-86" y="0" width="1844" height="900"/>

<!-- wall clock (decor, live hands) -->
${clockHands(now)}

<!-- wall calendar : schedule -->
<g class="hot" data-go="schedule" role="button" aria-label="Schedule">
  <rect class="hit" x="652" y="0" width="360" height="420" rx="24"/>
  ${calendar(now, ev, st.event_days)}
  ${pill(833, 392, 'Schedule', evSub(ev))}
</g>

<!-- corkboard : tasks -->
<g class="hot" data-go="tasks" role="button" aria-label="Tasks">
  <rect class="hit" x="1030" y="52" width="518" height="380" rx="24"/>
  ${notes}
  ${pill(1286, 404, 'Tasks', st.pending_count ? st.pending_count + ' to do' : '')}
</g>

<!-- desk clock : task timer -->
<g class="hot" data-go="timer" role="button" aria-label="Timer">
  <rect class="hit" x="300" y="500" width="172" height="240" rx="24"/>
  <text id="dc-t" x="390" y="582" font-size="${dc.mode === 'clock' ? 40 : 34}" font-weight="700" text-anchor="middle" fill="${dc.color}"
    font-family="DejaVu Sans Mono, Menlo, Consolas, monospace" letter-spacing="2">${dc.text}</text>
  ${dc.mode !== 'clock' ? `<circle cx="442" cy="552" r="5" fill="${dc.mode === 'cd' ? '#ffc35c' : '#ff7070'}" class="glow"/>` : ''}
  ${pill(386, 690, 'Timer')}
</g>

<!-- lamp : assistant -->
<g class="hot" data-go="assistant" role="button" aria-label="Assistant">
  <rect class="hit" x="474" y="340" width="190" height="400" rx="24"/>
  ${nudge ? `<g class="glow"><circle cx="508" cy="372" r="22" fill="#ff6a5a" stroke="${INK}" stroke-width="4"/><text x="508" y="384" font-size="34" text-anchor="middle" fill="#fff">!</text></g>` : ''}
  ${pill(574, 690, 'Assistant')}
</g>

<!-- monitor + mini Pi : device -->
<g class="hot" data-go="device" role="button" aria-label="Device">
  <rect class="hit" x="748" y="424" width="360" height="316" rx="24"/>
  <text id="pi-t" x="885" y="518" font-size="52" text-anchor="middle" fill="#a6f2c6">${dev.temp_c == null ? '—' : Math.round(dev.temp_c) + '°C'}</text>
  <text id="pi-s" x="885" y="556" font-size="28" text-anchor="middle" fill="#c9eed8">${dev.online ? 'online' : 'offline'}</text>
  <circle id="pi-led" cx="1083" cy="592" r="6" fill="${dev.online ? '#5ed39a' : '#ff7070'}" stroke="${INK}" stroke-width="2"/>
  ${pill(898, 690, 'Device', dev.online ? '' : 'offline')}
</g>

<!-- cabinet : about you -->
<g class="hot" data-go="memory" role="button" aria-label="About you">
  <rect class="hit" x="1376" y="448" width="224" height="416" rx="24"/>
  ${pill(1487, 478, 'About you', st.profile_count ? String(st.profile_count) : '')}
</g>
</svg>`;
}

const dateLine = (now) => `${WD[(now.getDay() + 6) % 7]}, ${MON[now.getMonth()]} ${now.getDate()}`;

export function gridHtml(st) {
  const now = nowDate(), ev = st.next_event, n = st.nudge, dev = st.device || {}, run = st.running_task;
  const tile = (go, ic, name, val, sub) => `<button class="tile" data-go="${go}">
    <div class="th">${icon(ic, 22)}${name}</div><div class="tv">${esc(val)}</div><div class="tt">${esc(sub)}</div></button>`;
  const top = (st.top_tasks || [])[0];
  return `<div class="gridhome">
    ${tile('schedule', 'calendar', 'Schedule', ev ? evTime(ev, now) : 'No events', ev ? trunc(ev.title, 18) + (evSub(ev) ? ' · ' + evSub(ev) : '') : 'Nothing coming up')}
    ${tile('tasks', 'list', 'Tasks', st.pending_count ? st.pending_count + ' to do' : 'All clear', run ? 'Working on: ' + trunc(run.title, 16) : top ? 'Next: ' + trunc(top.title, 18) : 'Tap to add one')}
    ${tile('assistant', 'sparkle', 'Assistant', n ? '1 reminder' : 'Ask me', n ? trunc(n.text, 60) : 'Schedule, tasks, estimates')}
    ${tile('memory', 'book', 'About you', st.profile_count + (st.profile_count === 1 ? ' note' : ' notes'), 'Only what you told me')}
    ${tile('device', 'cpu', 'Device', dev.temp_c == null ? '—' : Math.round(dev.temp_c) + '°C', (dev.online ? 'Online' : 'Offline') + (dev.cpu_pct != null ? ' · CPU ' + dev.cpu_pct + '%' : ''))}
    <button class="tile clk" data-go="timer"><div class="tv" id="g-time">${deskClock(st, now).text}</div><div class="tt" id="g-date">${st.countdown ? 'Countdown' : st.running_task ? 'Timer' : dateLine(now)}</div></button>
  </div>`;
}

// --- controller -----------------------------------------------------------
export function mountHome(el) {
  el.classList.add('home');
  el.innerHTML = '<div class="homemain" id="hm"></div><div class="nudgebar" id="nb"></div>';
  const hm = el.querySelector('#hm'), nb = el.querySelector('#nb');
  let lastSig = '', lastLayout = '';

  function sigOf(st) {
    return JSON.stringify([S.layout, st.next_event, st.event_days, nowDate().getDate(), st.top_tasks, st.pending_count, st.profile_count, !!st.nudge, st.running_task && st.running_task.id,
      st.countdown && [st.countdown.start, st.countdown.dur_sec],
      st.device && st.device.online, nowDate().getHours(), st.nudge && st.nudge.text]);
  }
  function drawBar(st) {
    const n = st.nudge, run = st.running_task;
    if (n) nb.className = 'nudgebar', nb.innerHTML = `${icon('sparkle', 22).replace('class="ic"', 'class="ic sp"')}<div class="ntxt2">${esc(n.text)}</div>
      <button class="btn sm primary" data-act="nb-start" data-id="${n.task_id}">${icon('play', 16)}Start timer</button><button class="btn sm" data-go="assistant">Details</button>`;
    else if (st.countdown) nb.className = 'nudgebar', nb.innerHTML = `${icon('play', 22).replace('class="ic"', 'class="ic sp"')}<div class="ntxt2">Countdown${st.countdown.task_title ? ` · "${esc(trunc(st.countdown.task_title, 24))}"` : ''}</div>
      <button class="btn sm" data-go="timer">Open</button>`;
    else if (run) nb.className = 'nudgebar', nb.innerHTML = `${icon('play', 22).replace('class="ic"', 'class="ic sp"')}<div class="ntxt2">Working on "${esc(trunc(run.title, 24))}"</div>
      <button class="btn sm" data-go="tasks/${run.id}">Open</button>`;
    else nb.className = 'nudgebar calm', nb.innerHTML = `${icon('sparkle', 22)}<div class="ntxt2">Nothing needs your attention right now.</div><button class="btn sm" data-go="assistant">Ask the assistant</button>`;
  }
  let cur = null;
  function update(st) {
    if (!st) return;
    stateAt = Date.now(); cur = st;
    const sig = sigOf(st);
    if (sig !== lastSig) {
      lastSig = sig;
      hm.innerHTML = S.layout === 'grid' ? gridHtml(st) : `<div class="scene">${sceneSvg(st)}</div>`;
      drawBar(st);
    } else if (S.layout !== 'grid') {
      const d = st.device || {}, t = hm.querySelector('#pi-t');
      if (t) t.textContent = d.temp_c == null ? '—' : Math.round(d.temp_c) + '°C';
    }
  }
  function tick() {
    const now = nowDate(), mm = now.getMinutes();
    if (S.layout === 'grid') {
      const t = hm.querySelector('#g-time'), d = hm.querySelector('#g-date');
      if (t) t.textContent = deskClock(cur, now).text;
      if (d && !(cur && (cur.countdown || cur.running_task))) d.textContent = dateLine(now);
    } else {
      const dc = hm.querySelector('#dc-t');
      if (dc) { const v = deskClock(cur, now); dc.textContent = v.text; dc.setAttribute('fill', v.color); }
      const h = hands(now), a = hm.querySelector('#hand-h'), b = hm.querySelector('#hand-m');
      if (a) a.setAttribute('transform', handT(h.h));
      if (b) b.setAttribute('transform', handT(h.m));
    }
    return mm;
  }
  return { update, tick, invalidate() { lastSig = ''; } };
}
