// App shell: stage scaling, top bar, hash router, state polling, global click delegation.
import { $, S, api, esc, icon, safeSet, toast, modal, fmtDur, WD, MON } from './util.js';
import { mountHome } from './scene.js';
import { tasks, assistant, schedule, memory, device, timer } from './pages.js';
import { play, unlockAudio } from './sound.js';
import { initKeyboard } from './keyboard.js';

const PAGES = { tasks, assistant, schedule, memory, device, timer };
const view = $('#view'), stage = $('#stage'), top = $('#topbar');
let cleanup = null, home = null, lastTouch = Date.now();
const params = new URLSearchParams(location.search);
if (params.has('kiosk')) document.body.classList.add('kiosk');

// ---- fit the 1024x600 stage into whatever window we are in (exact fit on the Pi => no transform)
function fit() {
  const k = Math.min(innerWidth / 1024, innerHeight / 600);
  if (Math.abs(k - 1) < 0.002) { stage.style.transform = ''; stage.style.left = stage.style.top = '0px'; return; }
  stage.style.transform = `scale(${k})`;
  stage.style.left = (innerWidth - 1024 * k) / 2 + 'px';
  stage.style.top = (innerHeight - 600 * k) / 2 + 'px';
}
addEventListener('resize', fit); fit();

// ---- top bar
function clockText() {
  const d = new Date(), h = params.get('hour');
  if (h !== null) d.setHours(+h);
  return `${WD[(d.getDay() + 6) % 7]}, ${MON[d.getMonth()]} ${d.getDate()}  ${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`;
}
function drawTop() {
  const st = S.state, chips = [];
  if (S.down) chips.push('<span class="chip bad"><i class="d"></i>Backend offline</span>');
  else if (st) {
    if (st.sample_present) chips.push('<button class="chip" data-go="device">Sample data</button>');
    const m = st.mode, cls = m.mode === 'online' ? 'on' : m.mode === 'offline' ? 'warn' : '';
    chips.push(`<span class="chip ${cls}">${esc(m.label)}</span>`);
    chips.push(`<span class="chip ${st.device.online ? 'on' : 'bad'}"><i class="d"></i>${st.device.online ? 'Online' : 'Offline'}</span>`);
  }
  top.innerHTML = `<span class="brand">Desk Assistant</span><span class="clock" id="clk">${clockText()}</span><span class="grow"></span>${chips.join('')}
    <button class="iconbtn" data-act="layout" aria-label="Switch home layout">${icon(S.layout === 'grid' ? 'room' : 'grid', 20)}</button>`;
}
setInterval(() => { const c = $('#clk'); if (c) c.textContent = clockText(); if (home) home.tick(); checkTimeUp(); }, 1000);

// ---- state polling
async function poll() {
  try { S.state = await api('/state'); S.at = Date.now(); S.down = false; } catch (e) { S.down = true; }
  drawTop();
  if (S.state) {
    if (home) home.update(S.state);
    else { const r = view.firstElementChild; if (r && r.__onstate) r.__onstate(); }
  }
}
setInterval(poll, 5000);

// ---- countdown finished: chime once and ask what next (from any page)
let alerted = null;
async function checkTimeUp() {
  const cd = S.state && S.state.countdown;
  if (!cd || alerted === cd.start + cd.dur_sec) return;
  const left = cd.remaining_sec - (Date.now() - (S.at || Date.now())) / 1000;
  if (left > 0) return;
  alerted = cd.start + cd.dur_sec;
  if (left < -20) return; // it ended while the screen was off or reloading: no late chime
  play('timeup');
  const mins = Math.round(cd.dur_sec / 60);
  const v = await modal({
    title: "Time's up",
    body: `<p>${cd.task_title ? `${mins} min on "${esc(cd.task_title)}".` : `Your ${mins} min timer is done.`}</p>
      <p class="muted">${cd.task_title ? 'Finished, or keep going? The timer keeps counting until you choose.' : 'Take a short break?'}</p>`,
    actions: cd.task_id
      ? [{ label: '+5 min', value: 'extend' }, { label: 'Keep going', value: 'keep' }, { label: 'Done', value: 'done', primary: true }]
      : [{ label: '+5 min', value: 'extend' }, { label: 'OK', value: 'stop', primary: true }],
  });
  try {
    if (v === 'extend') await api('/countdown', 'POST', { action: 'extend' });
    else if (v === 'done') {
      const r = await api(`/tasks/${cd.task_id}/complete`, 'POST', {});
      play('done'); toast(r.recorded_min ? `Done. Recorded ${fmtDur(r.recorded_min)}` : 'Done');
    } else await api('/countdown', 'POST', { action: 'stop' }); // OK / Keep going (task timer keeps counting up)
  } catch (err) { toast('Error: ' + err.message); }
  poll();
}

// ---- router
function route() {
  const h = location.hash.replace(/^#\/?/, ''), [name, arg] = h.split('/');
  if (cleanup) { try { cleanup(); } catch (e) { /* ignore */ } cleanup = null; }
  view.innerHTML = ''; home = null;
  stage.classList.toggle('warm', !PAGES[name]);
  const root = document.createElement('div'); root.className = 'pageroot'; view.appendChild(root);
  if (PAGES[name]) cleanup = PAGES[name].mount(root, arg);
  else { home = mountHome(root); if (S.state) home.update(S.state); }
  poll();
}
addEventListener('hashchange', route);

// ---- global click delegation
stage.addEventListener('click', async (e) => {
  const back = e.target.closest('[data-back]');
  if (back) { location.hash = '#/'; return; }
  const go = e.target.closest('[data-go]');
  if (go) { location.hash = '#/' + go.dataset.go; return; }
  const act = e.target.closest('[data-act]');
  if (!act) return;
  if (act.dataset.act === 'layout') {
    S.layout = S.layout === 'grid' ? 'room' : 'grid'; safeSet('layout', S.layout); drawTop();
    if (home) { home.invalidate(); home.update(S.state); }
  } else if (act.dataset.act === 'nb-start') {
    try {
      await api(`/tasks/${act.dataset.id}/timer`, 'POST', { action: 'start' });
      location.hash = '#/tasks/' + act.dataset.id;
    } catch (err) { toast('Error: ' + err.message); }
  }
});

// ---- on-screen keyboard (kiosk / touch / ?osk=1)
initKeyboard(stage, params);

// ---- kiosk niceties
addEventListener('contextmenu', (e) => e.preventDefault());
['pointerdown', 'keydown'].forEach((ev) => addEventListener(ev, () => { lastTouch = Date.now(); unlockAudio(); }, true));
addEventListener('keydown', (e) => {
  if (e.key === 'Escape' && $('#modal').hidden && location.hash && location.hash !== '#/') location.hash = '#/';
});
setInterval(() => { // after 3 idle minutes on a detail page, go back to the room
  const onHome = !location.hash || location.hash === '#/';
  if (!onHome && Date.now() - lastTouch > 180000 && $('#modal').hidden && document.activeElement.tagName !== 'INPUT') location.hash = '#/';
}, 10000);
addEventListener('unhandledrejection', (e) => { toast('Error: ' + (e.reason && e.reason.message || e.reason)); });

drawTop(); route();
