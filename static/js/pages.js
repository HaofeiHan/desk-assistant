// Detail pages. Each page: mount(root, arg) -> optional cleanup function.
import { $, esc, S, api, fmtDur, mmss, WD, MON, ymd, parseISO, hhmm, icon, toast, modal, confirmBox, busy } from './util.js';
import { play } from './sound.js';

function frame(title, body, { assist = true, right = '', cls = 'pcol' } = {}) {
  return `<section class="page"><div class="page-h"><button class="back" data-back aria-label="Back">${icon('back', 26)}</button>
    <h2>${esc(title)}</h2><div class="grow"></div>${right}
    ${assist ? `<button class="btn sm" data-go="assistant">${icon('sparkle', 18)}Assistant</button>` : ''}</div>
    <div class="page-b ${cls}">${body}</div></section>`;
}
const pct = (m) => Math.round((m - 1) * 100);

// ============================================================ tasks
export const tasks = {
  mount(root, arg) {
    const st = { tab: 'pending', sel: arg ? +arg : null, list: [], at: Date.now(), prop: null, bd: null };
    root.innerHTML = frame('Tasks & estimates', `<div class="tgrid"><div class="card list scroll" id="tl"></div>
      <div class="card detail" id="td"></div></div><div class="cap" id="tc"></div>`);
    const tl = $('#tl', root), td = $('#td', root), tc = $('#tc', root);
    const byId = (id) => st.list.find((t) => t.id === id);

    async function load() {
      st.list = (await api('/tasks')).tasks; st.at = Date.now();
      const cur = byId(st.sel);
      if (!cur || cur.status !== (st.tab === 'done' ? 'done' : 'pending')) {
        const first = st.list.find((t) => t.status === (st.tab === 'done' ? 'done' : 'pending'));
        st.sel = first ? first.id : null;
      }
      draw();
    }

    function estHtml(t) {
      if (t.status === 'done') return t.actual_min ? `took <b>${fmtDur(t.actual_min)}</b>` : 'no time recorded';
      if (!t.est_user_min) return 'no estimate';
      if (t.est.enough) return `you: ${t.est_user_min} min → <b>~${t.est.adjusted_min} min</b>`;
      return `you: ${t.est_user_min} min<span class="dim"> · learning</span>`;
    }
    function tags(t) {
      let s = '';
      if (t.sample) s += '<span class="tag sample">Sample</span>';
      if (t.running) s += '<span class="tag run">Running</span>';
      if (t.due_label) s += `<span class="tag ${t.due_label.startsWith('Overdue') ? 'late' : ''}">${esc(t.due_label)}</span>`;
      return s;
    }

    function drawList() {
      const np = st.list.filter((t) => t.status === 'pending').length, nd = st.list.length - np;
      const rows = st.list.filter((t) => t.status === (st.tab === 'done' ? 'done' : 'pending'));
      tl.innerHTML = `<div class="tabs"><button class="tab ${st.tab === 'pending' ? 'on' : ''}" data-act="tab" data-v="pending">To do ${np}</button>
        <button class="tab ${st.tab === 'done' ? 'on' : ''}" data-act="tab" data-v="done">Done ${nd}</button></div>` +
        (rows.length ? rows.map((t) => `<div class="trow ${t.id === st.sel ? 'sel' : ''}" data-act="select" data-id="${t.id}">
          <button class="cbwrap" data-act="toggle" data-id="${t.id}" aria-label="Done"><span class="cb ${t.status === 'done' ? 'on' : ''}">${t.status === 'done' ? icon('check', 20) : ''}</span></button>
          <div class="tmain"><div class="ttitle ${t.status === 'done' ? 'done' : ''}">${esc(t.title)}</div><div class="tsub">${tags(t)}</div></div>
          <div class="est">${estHtml(t)}</div></div>`).join('')
          : `<div class="empty"><div class="big">${st.tab === 'done' ? 'Nothing finished yet' : 'Add something to do'}</div>
             <div class="muted">${st.tab === 'done' ? 'Finished tasks show up here with their time.' : 'Type below, or tap an example.'}</div></div>`);
    }

    function drawDetail() {
      const t = byId(st.sel);
      if (!t) { td.innerHTML = '<div class="empty"><div class="muted">Pick a task to see details</div></div>'; return; }
      if (t.status === 'done') {
        td.innerHTML = `<div class="dh">DONE</div><div class="dtitle">${esc(t.title)}</div>
          <div class="dline">${t.est_user_min ? `You guessed ${t.est_user_min} min` : 'No estimate'} · ${t.actual_min ? `took <b>${fmtDur(t.actual_min)}</b>` : 'no time recorded'}</div>
          ${t.sample ? '<div class="dbasis"><span class="tag sample">Sample</span> demo data</div>' : ''}
          <div class="grow"></div><div class="dfoot"><button class="btn" data-act="reopen">Reopen</button>
          <button class="btn sm ghost danger" data-act="delete">Delete</button></div>`;
        return;
      }
      const e = t.est; let line = '', basis = '';
      if (t.est_user_min && e.enough) {
        line = `You guessed ${t.est_user_min} min. From your history: <b>~${t.est.adjusted_min} min</b>`;
        const p = pct(e.multiplier);
        basis = `Based on ${e.n} ${e.basis === 'sample' ? '<span class="tag sample">Sample</span>' : ''}records: you usually ${p > 0 ? 'take ' + p + '% longer' : p < 0 ? 'take ' + (-p) + '% less' : 'hit your estimate'}`;
      } else if (t.est_user_min) {
        line = `You guessed ${t.est_user_min} min`;
        basis = `Needs 3 timed tasks to learn your pace (has ${e.n}), so your guess is kept`;
      } else { line = 'No estimate yet'; basis = 'Give a rough time and it will be adjusted to your pace'; }
      const subs = st.bd && st.bd.id === t.id
        ? `<div class="bd"><div class="bdh"><span class="muted sm">${st.bd.mode === 'online' ? 'Suggested by the language model' : 'Suggested steps (offline rules)'}</span><span class="grow"></span>
           <button class="btn sm primary" data-act="bd-ok">Use</button><button class="btn sm" data-act="bd-no">Dismiss</button></div>
           ${st.bd.steps.map((s, i) => `<div class="srow"><span class="n">${i + 1}</span>${esc(s)}</div>`).join('')}</div>`
        : (t.subtasks.length ? t.subtasks.map((s, i) => `<div class="srow" data-act="sub" data-i="${i}"><span class="cb s ${s.done ? 'on' : ''}">${s.done ? icon('check', 16) : ''}</span><span class="${s.done ? 'done' : ''}">${esc(s.text)}</span></div>`).join('')
          : '<div class="muted sm">No steps yet. Tap Break down, or long-press the task on the left.</div>');
      const el = t.elapsed_sec + (t.running ? (Date.now() - st.at) / 1000 : 0);
      td.innerHTML = `<div class="dtitle">${esc(t.title)}</div>
        <div class="dline">${line}</div><div class="dbasis">${basis}</div>
        <div class="dsub"><span>STEPS</span><span class="row gap"><button class="btn sm ghost danger" data-act="delete">Delete</button><button class="btn sm" data-act="breakdown">Break down</button></span></div>
        <div class="subs scroll">${subs}</div>
        <div class="timer"><div class="tm" id="tm">${mmss(el)}</div>
          <div class="tnote">Time spent · <a class="lnk" data-go="timer">countdown on the desk clock</a></div>
          <div class="tbtns"><button class="btn" data-act="timer">${icon(t.running ? 'pause' : 'play', 18)}${t.running ? 'Pause' : 'Start'}</button>
          <button class="btn primary" data-act="finish">${icon('check', 18)}Done</button></div></div>`;
    }

    function drawCap() {
      if (st.prop) {
        const p = st.prop;
        const est = p.est_min ? `${p.est_min} min${p.estimate && p.estimate.enough ? ` (~${p.estimate.adjusted_min} min for you)` : ''}` : 'no estimate';
        tc.innerHTML = `<div class="prop"><div class="pt"><div class="muted sm">You said: "${esc(p.raw)}"</div>
          <div class="ptitle"><b>${esc(p.title)}</b> · ${esc(p.due_label || 'no due date')} · ${est}</div>
          <div class="muted xs">${p.parser === 'llm' ? 'Title by the language model, date and time read by code' : 'Read by offline rules'}. Nothing is saved until you confirm.</div></div>
          <div class="row gap"><button class="btn" data-act="pedit">Edit</button><button class="btn primary" data-act="pok">${icon('check', 18)}Add</button></div></div>`;
        return;
      }
      tc.innerHTML = `<div class="chips"><span class="muted sm">Try:</span>
        <button class="chip-btn" data-act="ex" data-t="Finish README by Tuesday, about 30 minutes">Finish README by Tuesday, about 30 minutes</button>
        <button class="chip-btn" data-act="ex" data-t="Homework due tomorrow, 1 hour">Homework due tomorrow, 1 hour</button></div>
        <div class="row gap"><input class="inp" id="capin" placeholder="Something to do, e.g. essay by Fri, 2 hours" maxlength="200">
        <button class="btn primary" data-act="cap">${icon('plus', 18)}Add</button></div>`;
    }
    function draw() { drawList(); drawDetail(); }

    async function finish(t) {
      const el = t.elapsed_sec + (t.running ? (Date.now() - st.at) / 1000 : 0);
      let body = {};
      if (el < 30) {
        const v = await modal({ title: 'How long did it actually take?', body: '<p class="muted">This is how the assistant learns your pace.</p>',
          chips: [10, 15, 20, 30, 45, 60, 90].map((m) => ({ label: m + ' min', value: String(m) })),
          actions: [{ label: 'Cancel', value: null }, { label: 'Skip', value: 'skip' }] });
        if (v === null) return;
        body = v === 'skip' ? { use_timer: false } : { actual_min: +v };
      }
      const r = await api(`/tasks/${t.id}/complete`, 'POST', body);
      play('done');
      toast(r.recorded_min ? `Done. Recorded ${fmtDur(r.recorded_min)}` : 'Done');
      await load();
    }

    async function submitCap(text) {
      text = (text || '').trim();
      if (!text) return toast('Type something first');
      if (st.capBusy) return;
      const llm = S.state && S.state.mode && S.state.mode.mode === 'online';
      st.capBusy = true; const done = llm ? busy('Reading your sentence') : () => {};
      try { st.prop = (await api('/capture', 'POST', { text })).proposal; } finally { done(); st.capBusy = false; }
      drawCap();
    }
    async function doBreakdown() {
      const t = byId(st.sel);
      if (!t || t.status !== 'pending') return;
      if (st.bdBusy) return;
      st.bdBusy = true; const done = busy('Breaking it down');
      let r;
      try { r = await api(`/tasks/${t.id}/breakdown`, 'POST'); } finally { done(); st.bdBusy = false; }
      st.bd = { id: t.id, steps: r.steps, mode: r.mode }; drawDetail();
    }

    let lp = null, fired = false;
    tl.onpointerdown = (e) => {
      const row = e.target.closest('.trow');
      if (!row || e.target.closest('.cbwrap')) return;
      fired = false;
      lp = setTimeout(() => { fired = true; st.sel = +row.dataset.id; draw(); doBreakdown().catch(() => {}); }, 650);
    };
    const cancelLp = () => clearTimeout(lp);
    tl.onpointerup = tl.onpointerleave = tl.onpointercancel = cancelLp;
    tl.onpointermove = (e) => { if (Math.abs(e.movementX) + Math.abs(e.movementY) > 6) cancelLp(); };

    root.onclick = async (e) => {
      const el = e.target.closest('[data-act]');
      if (!el) return;
      if (fired) { fired = false; return; }
      const act = el.dataset.act, id = +el.dataset.id, t = byId(id || st.sel);
      try {
        if (act === 'tab') { st.tab = el.dataset.v; st.sel = null; await load(); }
        else if (act === 'select') { st.sel = id; st.bd = null; draw(); }
        else if (act === 'toggle') {
          if (t.status === 'done') { await api(`/tasks/${id}/reopen`, 'POST'); await load(); }
          else { st.sel = id; await finish(t); }
        } else if (act === 'timer') {
          await api(`/tasks/${t.id}/timer`, 'POST', { action: t.running ? 'pause' : 'start' }); await load();
        } else if (act === 'finish') await finish(t);
        else if (act === 'reopen') { await api(`/tasks/${t.id}/reopen`, 'POST'); st.tab = 'pending'; await load(); }
        else if (act === 'delete') {
          if (await confirmBox('Delete this task?', `"${esc(t.title)}" will be deleted. This can't be undone.`, 'Delete', true)) {
            await api(`/tasks/${t.id}`, 'DELETE'); st.sel = null; await load();
          }
        } else if (act === 'breakdown') await doBreakdown();
        else if (act === 'bd-no') { st.bd = null; drawDetail(); }
        else if (act === 'bd-ok') {
          await api(`/tasks/${t.id}`, 'PATCH', { subtasks: st.bd.steps.map((s) => ({ text: s, done: false })) });
          st.bd = null; await load();
        } else if (act === 'sub') {
          const subs = t.subtasks.map((s, i) => (i === +el.dataset.i ? { ...s, done: !s.done } : s));
          await api(`/tasks/${t.id}`, 'PATCH', { subtasks: subs }); await load();
        } else if (act === 'ex') await submitCap(el.dataset.t);
        else if (act === 'cap') await submitCap($('#capin', root).value);
        else if (act === 'pedit') { const raw = st.prop.raw; st.prop = null; drawCap(); $('#capin', root).value = raw; }
        else if (act === 'pok') {
          const p = st.prop;
          const r = await api('/tasks', 'POST', { title: p.title, due: p.due, est_user_min: p.est_min });
          st.prop = null; st.tab = 'pending'; st.sel = r.task.id; drawCap(); await load(); toast('Added');
        }
      } catch (err) { toast('Error: ' + err.message); }
    };
    tc.onkeydown = (e) => { if (e.key === 'Enter' && e.target.id === 'capin') submitCap(e.target.value).catch((x) => toast(x.message)); };

    const tick = setInterval(() => {
      const t = byId(st.sel), el = $('#tm', root);
      if (t && el && t.status === 'pending') el.textContent = mmss(t.elapsed_sec + (t.running ? (Date.now() - st.at) / 1000 : 0));
    }, 1000);
    drawCap(); load().catch((e) => toast('Could not load: ' + e.message));
    return () => { clearInterval(tick); root.onclick = null; };
  },
};

// ============================================================ timer (desk clock)
// Count up (needs a task, so the time is recorded) or count down 5-120 min (task optional).
export const timer = {
  mount(root) {
    const st = { mode: 'down', min: (S.state && S.state.cd_minutes) || 25, task: null, list: [], sig: '' };
    root.innerHTML = frame('Timer', '<div id="tw" class="tmrwrap"></div>');
    const tw = $('#tw', root);
    const since = () => (Date.now() - (S.at || Date.now())) / 1000;
    const cdNow = () => { const c = S.state && S.state.countdown; return c ? c.remaining_sec - since() : null; };
    const runNow = () => { const r = S.state && S.state.running_task; return r ? r.elapsed_sec + since() : null; };
    const fmtCd = (sec) => (sec < 0 ? '+' + mmss(-sec) : mmss(Math.ceil(sec)));

    function drawSetup() {
      const pend = st.list.filter((t) => t.status === 'pending');
      if (st.mode === 'up' && !pend.some((t) => t.id === st.task)) st.task = pend[0] ? pend[0].id : null;
      const rows = (st.mode === 'down' ? [{ id: null, title: 'No task (just a timer)' }] : []).concat(pend);
      tw.innerHTML = `<div class="card tmrl">
          <div class="seg"><button class="${st.mode === 'up' ? 'on' : ''}" data-act="mode" data-v="up">Count up</button><button class="${st.mode === 'down' ? 'on' : ''}" data-act="mode" data-v="down">Countdown</button></div>
          <div class="tbig">${st.mode === 'down'
            ? `<button class="step" data-act="minus" ${st.min <= 5 ? 'disabled' : ''} aria-label="5 minutes less">−</button><div class="tnum">${st.min}<span class="u">min</span></div><button class="step" data-act="plus" ${st.min >= 120 ? 'disabled' : ''} aria-label="5 minutes more">+</button>`
            : '<div class="tnum">00:00</div>'}</div>
          <div class="muted sm tc">${st.mode === 'down' ? 'Tap − or + to change by 5 minutes (5–120). A chime plays at the end.' : 'Counts up from zero. Pick a task so the time is recorded.'}</div>
          <button class="btn primary bigbtn" data-act="start" ${st.mode === 'up' && !st.task ? 'disabled' : ''}>${icon('play', 22)}Start</button>
        </div>
        <div class="card tmrr scroll"><div class="tsl">TASK</div>
          ${rows.length ? rows.map((t) => `<button class="pick ${t.id === st.task ? 'on' : ''}" data-act="pick" data-id="${t.id === null ? '' : t.id}"><span class="rd"></span><span>${esc(t.title)}</span></button>`).join('')
            : '<div class="muted sm">No tasks yet. Add one on the Tasks page.</div>'}
          ${st.mode === 'down' ? '<div class="muted xs pnote">Time with a task counts toward your estimates. Without a task nothing is recorded.</div>' : ''}
        </div>`;
    }

    function drawRun() {
      const cd = S.state.countdown, run = S.state.running_task, task = cd ? cd.task_title : run.title;
      const btns = cd
        ? `<button class="btn" data-act="extend">${icon('plus', 18)}5 min</button>
           ${cd.task_id ? `<button class="btn" data-act="cd-pause">${icon('pause', 18)}Pause</button><button class="btn primary" data-act="done" data-id="${cd.task_id}">${icon('check', 18)}Done</button>`
             : `<button class="btn primary" data-act="cd-stop">Stop</button>`}`
        : `<button class="btn" data-act="up-pause" data-id="${run.id}">${icon('pause', 18)}Pause</button><button class="btn primary" data-act="done" data-id="${run.id}">${icon('check', 18)}Done</button>`;
      tw.innerHTML = `<div class="card tmrrun">
        <div class="tsl">${cd ? 'COUNTDOWN' : 'COUNTING UP'} · ${task ? esc(task) : 'no task'}</div>
        <div class="tnum huge" id="tn"></div>
        ${cd ? '<div class="tbar"><i id="tb"></i></div>' : ''}
        <div class="row gap tbtns2">${btns}</div></div>`;
      tick();
    }

    function tick() {
      const tn = $('#tn', root); if (!tn) return;
      const cd = S.state && S.state.countdown;
      if (cd) {
        const r = cdNow(); tn.textContent = fmtCd(r); tn.classList.toggle('over', r < 0);
        const b = $('#tb', root); if (b) b.style.width = Math.max(0, Math.min(100, (1 - r / cd.dur_sec) * 100)) + '%';
      } else if (S.state && S.state.running_task) tn.textContent = mmss(runNow());
    }

    function draw() {
      const s = S.state || {}, running = s.countdown || s.running_task;
      st.sig = JSON.stringify([s.countdown && [s.countdown.start, s.countdown.dur_sec, s.countdown.task_id], s.running_task && s.running_task.id]);
      if (running) drawRun(); else drawSetup();
    }
    async function refresh() { S.state = await api('/state'); S.at = Date.now(); draw(); }
    root.__onstate = () => {
      const s = S.state || {};
      const sig = JSON.stringify([s.countdown && [s.countdown.start, s.countdown.dur_sec, s.countdown.task_id], s.running_task && s.running_task.id]);
      if (sig !== st.sig) draw();
    };

    root.onclick = async (e) => {
      const el = e.target.closest('[data-act]'); if (!el) return;
      const act = el.dataset.act;
      try {
        if (act === 'mode') { st.mode = el.dataset.v; if (st.mode === 'down') st.task = null; drawSetup(); }
        else if (act === 'minus' || act === 'plus') { st.min = Math.max(5, Math.min(120, st.min + (act === 'plus' ? 5 : -5))); drawSetup(); }
        else if (act === 'pick') { st.task = el.dataset.id ? +el.dataset.id : null; drawSetup(); }
        else if (act === 'start') {
          if (st.mode === 'down') await api('/countdown', 'POST', { action: 'start', minutes: st.min, task_id: st.task });
          else await api(`/tasks/${st.task}/timer`, 'POST', { action: 'start' });
          await refresh();
        } else if (act === 'extend') { await api('/countdown', 'POST', { action: 'extend' }); await refresh(); toast('5 more minutes'); }
        else if (act === 'cd-stop') { await api('/countdown', 'POST', { action: 'stop' }); await refresh(); }
        else if (act === 'cd-pause') { await api('/countdown', 'POST', { action: 'stop', pause_task: true }); await refresh(); toast('Paused. Time so far is kept.'); }
        else if (act === 'up-pause') { await api(`/tasks/${el.dataset.id}/timer`, 'POST', { action: 'pause' }); await refresh(); toast('Paused. Time so far is kept.'); }
        else if (act === 'done') {
          const r = await api(`/tasks/${el.dataset.id}/complete`, 'POST', {});
          play('done'); toast(r.recorded_min ? `Done. Recorded ${fmtDur(r.recorded_min)}` : 'Done');
          st.list = (await api('/tasks')).tasks; await refresh();
        }
      } catch (err) { toast('Error: ' + err.message); }
    };
    const iv = setInterval(tick, 500);
    draw();
    api('/tasks').then((r) => { st.list = r.tasks; if (!(S.state && (S.state.countdown || S.state.running_task))) drawSetup(); }).catch(() => {});
    return () => { clearInterval(iv); root.onclick = null; };
  },
};

// ======================================================== assistant
const QUICK = ['What should I do first?', "What's on my schedule?", 'Break down my next task', 'What do you know about me?', 'How is the device doing?', 'I think README takes 30 min. How long really?'];
export const assistant = {
  mount(root) {
    const st = { msgs: [], busy: false, srcs: null, why: false };
    root.innerHTML = frame('Assistant', `<div class="chatcol"><div id="ncard"></div><div class="card chat scroll" id="log"></div>
      <div class="inrow"><input class="inp" id="msg" placeholder="Ask about your schedule, tasks, estimates…" maxlength="200">
      <button class="btn primary" data-act="send">${icon('send', 18)}Send</button></div></div>
      <div class="sidecol"><div class="card" id="srcs"></div><div class="card" id="qs"></div></div>`,
      { assist: false, cls: 'prow', right: '<button class="btn sm ghost" data-act="clear">Clear chat</button>' });
    const log = $('#log', root);

    function modeNote(m) {
      if (m === 'demo') return 'Offline rules';
      if (m === 'offline') return 'No connection · offline rules';
      return '';
    }
    function drawLog() {
      const hello = !st.msgs.length ? `<div class="bub a">Hi, I'm your desk assistant. Ask me about your schedule, tasks and estimates. Say "Remember: …" and I'll ask before saving it to About You.</div>` : '';
      log.innerHTML = hello + st.msgs.map((m, i) => {
        if (m.role === 'user') return `<div class="bub u">${esc(m.text)}</div>`;
        const meta = m.meta || {};
        const acts = (meta.actions || []).map((a, j) => `<button class="act ${a.done ? 'done' : ''}" data-act="action" data-m="${i}" data-a="${j}">${esc(a.done ? 'Done' : a.label)}</button>`).join('');
        const note = modeNote(meta.mode);
        return `<div class="bub a ${m.typing ? 'typing' : ''}">${m.typing ? '<span class="dots"><i></i><i></i><i></i></span>' : esc(m.text)}
          ${acts ? `<div class="acts">${acts}</div>` : ''}${note ? `<div class="note">${note}</div>` : ''}</div>`;
      }).join('');
      log.scrollTop = log.scrollHeight;
    }
    function drawSrcs() {
      let srcs = st.srcs, title = 'THIS ANSWER USED';
      if (!srcs) {
        const n = S.state && S.state.nudge; title = 'WATCHING RIGHT NOW';
        srcs = [];
        if (n && n.event) srcs.push({ icon: 'calendar', label: 'Schedule', page: 'schedule', detail: `${hhmm(parseISO(n.event.start))} ${n.event.title}` });
        if (n) srcs.push({ icon: 'list', label: 'Tasks', page: 'tasks', detail: `${n.task_title}${n.est_min ? ', about ' + n.est_min + ' min (computed)' : ''}` });
      }
      $('#srcs', root).innerHTML = `<div class="dh">${title}</div>` + (srcs.length ? srcs.map((s) => `<div class="src" data-go="${s.page}">${icon({ checklist: 'list', notebook: 'book' }[s.icon] || s.icon, 20)}
        <div><div class="slabel">${esc(s.label)}</div><div class="sdet">${esc(s.detail)}</div></div></div>`).join('')
        : '<div class="muted sm">Ask something and I\'ll list what the answer was based on.</div>');
    }
    function drawNudge() {
      const n = S.state && S.state.nudge, el = $('#ncard', root);
      if (!n) { el.innerHTML = ''; return; }
      el.innerHTML = `<div class="ncard"><div class="nh">${icon('sparkle', 16)}Reminder<button class="why" data-act="why">Why?</button></div>
        <div class="ntxt">${esc(n.text)}</div>${st.why ? `<div class="nwhy">${esc(n.reason || '')}</div>` : ''}
        <div class="row gap"><button class="btn sm primary" data-act="n-start">${icon('play', 16)}Start timer</button>
        <button class="btn sm" data-act="n-snooze">In 30 min</button><button class="btn sm ghost" data-act="n-mute">Stop these</button></div></div>`;
    }
    function drawQs() {
      $('#qs', root).innerHTML = `<div class="dh">TRY ASKING</div><div class="chips wrap">${QUICK.map((q) => `<button class="chip-btn" data-act="q" data-t="${esc(q)}">${esc(q)}</button>`).join('')}</div>`;
    }

    async function send(text) {
      text = (text || '').trim();
      if (!text || st.busy) return;
      st.busy = true; $('#msg', root).value = '';
      st.msgs.push({ role: 'user', text }, { role: 'assistant', text: '', typing: true });
      drawLog();
      try {
        const r = await api('/chat', 'POST', { message: text });
        st.msgs.pop();
        st.msgs.push({ role: 'assistant', text: r.reply, meta: { sources: r.sources, actions: r.actions, mode: r.mode } });
        st.srcs = r.sources;
      } catch (e) {
        st.msgs.pop(); st.msgs.push({ role: 'assistant', text: 'Could not reach the assistant: ' + e.message, meta: {} });
      }
      st.busy = false; drawLog(); drawSrcs();
    }

    root.onclick = async (e) => {
      const el = e.target.closest('[data-act]');
      if (!el) return;
      const act = el.dataset.act, n = S.state && S.state.nudge;
      try {
        if (act === 'send') await send($('#msg', root).value);
        else if (act === 'q') await send(el.dataset.t);
        else if (act === 'why') { st.why = !st.why; drawNudge(); }
        else if (act === 'clear') { await api('/chat', 'DELETE'); st.msgs = []; st.srcs = null; drawLog(); drawSrcs(); }
        else if (act === 'n-start' && n) { await api(`/tasks/${n.task_id}/timer`, 'POST', { action: 'start' }); location.hash = '#/tasks/' + n.task_id; }
        else if (act === 'n-snooze') { await api('/nudge/snooze', 'POST', { minutes: 30 }); toast('Reminding you in 30 min'); await root.__refresh(); }
        else if (act === 'n-mute' && n) {
          if (await confirmBox('Stop this kind of reminder?', 'This is saved as a line in About You. Delete it there any time to turn it back on.', 'Stop them')) {
            await api('/nudge/mute', 'POST', { kind: n.kind }); toast('Saved'); await root.__refresh();
          }
        } else if (act === 'action') {
          const m = st.msgs[+el.dataset.m], a = m.meta.actions[+el.dataset.a];
          if (a.done) return;
          if (a.type === 'open') location.hash = '#/' + a.page;
          else if (a.type === 'remember') { await api('/profile', 'POST', { text: a.text }); a.done = true; toast('Saved to About You'); drawLog(); }
          else if (a.type === 'apply_breakdown') {
            await api(`/tasks/${a.task_id}`, 'PATCH', { subtasks: a.steps.map((s) => ({ text: s, done: false })) });
            a.done = true; toast('Added to the task'); drawLog();
          }
        }
      } catch (err) { toast('Error: ' + err.message); }
    };
    root.onkeydown = (e) => { if (e.key === 'Enter' && e.target.id === 'msg') send(e.target.value); };
    root.__refresh = async () => { drawNudge(); drawSrcs(); };
    root.__onstate = () => { drawNudge(); if (!st.srcs) drawSrcs(); };

    drawNudge(); drawSrcs(); drawQs(); drawLog();
    api('/chat').then((r) => {
      st.msgs = r.messages.map((m) => ({ role: m.role, text: m.text, meta: m.meta }));
      const last = [...st.msgs].reverse().find((m) => m.role === 'assistant' && m.meta && m.meta.sources);
      st.srcs = last ? last.meta.sources : null;
      drawLog(); drawSrcs();
    }).catch(() => {});
    return () => { root.onclick = null; root.onkeydown = null; root.__refresh = null; root.__onstate = null; };
  },
};

// ======================================================== schedule
// Events added on the Pi can be added, edited and deleted here. Google Calendar events are read-only.
const LENS = [15, 30, 45, 60, 90, 120, 180];
const lenLabel = (m) => (m < 60 ? m + 'm' : m % 60 ? (m / 60).toFixed(1).replace('.0', '') + 'h' : m / 60 + 'h');
const dayDiff = (d, today) => Math.round((new Date(d.getFullYear(), d.getMonth(), d.getDate()) - today) / 864e5);
const dayName = (d, today) => { const x = dayDiff(d, today); return x === 0 ? 'Today' : x === 1 ? 'Tomorrow' : WD[(d.getDay() + 6) % 7]; };
const p2 = (n) => String(n).padStart(2, '0');

export const schedule = {
  mount(root) {
    let data = null, skew = 0, ed = null; // ed = the event being edited (null = list view)
    const nowMs = () => Date.now() + skew;
    const today0 = () => { const d = new Date(nowMs()); return new Date(d.getFullYear(), d.getMonth(), d.getDate()); };

    function shell() {
      root.innerHTML = frame(ed ? (ed.id ? 'Edit event' : 'New event') : 'Schedule', ed ? '<div class="card evform" id="ef"></div>'
        : '<div class="schgrid"><div class="card hero" id="hero"></div><div class="card scroll" id="evl"></div></div>',
      { assist: !ed, right: ed ? '' : `<button class="btn sm primary" data-act="new">${icon('plus', 18)}Add event</button>` });
      if (ed) { root.querySelector('[data-back]').removeAttribute('data-back'); root.querySelector('.back').dataset.act = 'cancel'; }
    }

    function drawList() {
      if (!data || ed) return;
      const evs = data.events.map((e) => ({ ...e, s: parseISO(e.start), e: parseISO(e.end) }));
      const cur = evs.find((e) => e.e.getTime() > nowMs());
      const hero = $('#hero', root), t0 = today0();
      if (cur) {
        const m = Math.round((cur.s.getTime() - nowMs()) / 60000);
        hero.innerHTML = `<div class="dh">NEXT UP</div><div class="big2">${m > 0 ? 'in ' + fmtDur(m) : 'Now'}</div>
          <div class="dtitle">${esc(cur.title)}</div><div class="dline">${dayName(cur.s, t0)} · ${cur.all_day ? 'All day' : hhmm(cur.s) + ' – ' + hhmm(cur.e)}${srcTag(cur)}</div>`;
      } else hero.innerHTML = '<div class="dh">NEXT UP</div><div class="big2">Nothing soon</div>';
      const info = data.info, notes = [];
      if (info.source === 'ics' || info.google) notes.push('Google Calendar events are read-only here. Change them in Google.');
      if (info.has_samples) notes.push('Showing sample events. Clear them on the Device page.');
      if (info.error) notes.push('Could not read Google Calendar: ' + esc(info.error));
      notes.push('Tap an event you added to edit it.');
      hero.innerHTML += `<div class="grow"></div><div class="muted sm">${notes.join('<br>')}</div>`;
      let last = '', html = '';
      evs.filter((e) => e.e.getTime() > nowMs() - 3 * 36e5).forEach((e, i) => {
        const lab = `${dayName(e.s, t0)} · ${MON[e.s.getMonth()]} ${e.s.getDate()}`;
        if (lab !== last) { html += `<div class="dayh">${lab}</div>`; last = lab; }
        html += `<div class="evr ${e.editable ? 'ed' : ''}" ${e.editable ? `data-act="edit" data-i="${i}"` : ''}><div class="evt">${e.all_day ? 'All day' : hhmm(e.s)}</div>
          <div class="evn">${esc(e.title)}${srcTag(e)}</div>${e.editable ? `<span class="evi">${icon('edit', 18)}</span>` : ''}</div>`;
      });
      $('#evl', root).innerHTML = html || `<div class="empty"><div class="big">Nothing scheduled</div><div class="muted">Tap "Add event" to put something on the calendar.</div></div>`;
      $('#evl', root).__evs = evs;
    }
    const srcTag = (e) => (e.sample ? ' <span class="tag sample">Sample</span>' : e.source === 'google' ? ' <span class="tag">Google</span>' : '');

    function drawForm() {
      const t0 = today0(), d = ed.date, x = dayDiff(d, t0);
      const days = [...Array(7)].map((_, k) => new Date(t0.getFullYear(), t0.getMonth(), t0.getDate() + k));
      const dayChips = days.map((dd) => `<button class="chip-btn ${dayDiff(dd, d) === 0 ? 'on' : ''}" data-act="day" data-v="${ymd(dd)}">${dayName(dd, t0)}<span class="dim"> ${dd.getDate()}</span></button>`).join('');
      $('#ef', root).innerHTML = `
        <div class="frow"><span class="fl">Title</span><input class="inp" id="eti" maxlength="80" placeholder="e.g. Group meeting" value="${esc(ed.title)}"></div>
        <div class="frow"><span class="fl">Day</span><div class="chips">${dayChips}</div>
          <span class="grow"></span><button class="iconbtn" data-act="dprev" aria-label="Previous day">${icon('left', 20)}</button>
          <span class="fval">${MON[d.getMonth()]} ${d.getDate()}${x >= 7 || x < 0 ? ' · ' + WD[(d.getDay() + 6) % 7] : ''}</span>
          <button class="iconbtn" data-act="dnext" aria-label="Next day">${icon('right', 20)}</button></div>
        <div class="frow"><span class="fl">Time</span>
          <button class="chip-btn ${ed.all_day ? 'on' : ''}" data-act="allday">All day</button>
          ${ed.all_day ? '' : `<span class="stepper"><button class="iconbtn" data-act="h-" aria-label="Earlier hour">${icon('minus', 20)}</button>
            <span class="fval big">${p2(ed.h)}</span><button class="iconbtn" data-act="h+" aria-label="Later hour">${icon('plus', 20)}</button></span>
            <span class="fval big">:</span>
            <span class="stepper"><button class="iconbtn" data-act="m-" aria-label="Earlier minutes">${icon('minus', 20)}</button>
            <span class="fval big">${p2(ed.m)}</span><button class="iconbtn" data-act="m+" aria-label="Later minutes">${icon('plus', 20)}</button></span>`}</div>
        ${ed.all_day ? '' : `<div class="frow"><span class="fl">Length</span><div class="chips">${LENS.map((m) => `<button class="chip-btn ${ed.len === m ? 'on' : ''}" data-act="len" data-v="${m}">${lenLabel(m)}</button>`).join('')}</div>
          <span class="grow"></span><span class="muted sm">ends ${hhmm(new Date(2000, 0, 1, ed.h, ed.m + ed.len))}</span></div>`}
        <div class="grow"></div>
        <div class="ffoot">${ed.id ? `<button class="btn ghost danger" data-act="del">${icon('trash', 18)}Delete</button>` : ''}<span class="grow"></span>
          <button class="btn" data-act="cancel">Cancel</button><button class="btn primary" data-act="save">${icon('check', 18)}Save</button></div>`;
    }

    function open(e) {
      if (e) {
        const s = parseISO(e.start), en = parseISO(e.end);
        ed = { id: e.id, title: e.title, date: new Date(s.getFullYear(), s.getMonth(), s.getDate()), all_day: e.all_day,
          h: s.getHours(), m: s.getMinutes(), len: e.all_day ? 60 : Math.max(5, Math.round((en - s) / 60000)) };
      } else {
        const n = new Date(nowMs()), h = Math.min(23, n.getHours() + 1);
        ed = { id: null, title: '', date: today0(), all_day: false, h, m: 0, len: 60 };
      }
      shell(); drawForm();
      if (!ed.id) setTimeout(() => { const i = $('#eti', root); if (i) i.focus(); }, 50);
    }
    function close() { ed = null; shell(); drawList(); }
    const keepTitle = () => { const i = $('#eti', root); if (i && ed) ed.title = i.value; };

    async function save() {
      keepTitle();
      const title = ed.title.trim();
      if (!title) { toast('Give the event a title'); $('#eti', root).focus(); return; }
      const body = { title, date: ymd(ed.date), all_day: ed.all_day, time: `${p2(ed.h)}:${p2(ed.m)}`, duration_min: ed.len };
      await api(ed.id ? '/events/' + ed.id : '/events', ed.id ? 'PATCH' : 'POST', body);
      toast(ed.id ? 'Event updated' : 'Event added');
      ed = null; shell(); await load();
    }

    root.onclick = async (ev) => {
      const el = ev.target.closest('[data-act]'); if (!el) return;
      const act = el.dataset.act;
      try {
        if (act === 'new') open(null);
        else if (act === 'edit') open($('#evl', root).__evs[+el.dataset.i]);
        else if (act === 'cancel') close();
        else if (act === 'save') await save();
        else if (act === 'del') {
          if (await confirmBox('Delete this event?', `"${esc(ed.title)}" will be removed from the Pi.`, 'Delete', true)) {
            await api('/events/' + ed.id, 'DELETE'); toast('Event deleted'); ed = null; shell(); await load();
          }
        } else if (ed) {
          keepTitle();
          if (act === 'day') { const [y, mo, d] = el.dataset.v.split('-').map(Number); ed.date = new Date(y, mo - 1, d); }
          else if (act === 'dprev' || act === 'dnext') ed.date = new Date(ed.date.getFullYear(), ed.date.getMonth(), ed.date.getDate() + (act === 'dnext' ? 1 : -1));
          else if (act === 'allday') ed.all_day = !ed.all_day;
          else if (act === 'h-' || act === 'h+') ed.h = (ed.h + (act === 'h+' ? 1 : 23)) % 24;
          else if (act === 'm-' || act === 'm+') ed.m = (Math.round(ed.m / 5) * 5 + (act === 'm+' ? 5 : 55)) % 60;
          else if (act === 'len') ed.len = +el.dataset.v;
          drawForm();
        }
      } catch (err) { toast('Error: ' + err.message); }
    };
    root.onkeydown = (e) => { if (e.key === 'Enter' && e.target.id === 'eti') { keepTitle(); e.target.blur(); } };

    async function load() {
      data = await api('/events'); skew = parseISO(data.now).getTime() - Date.now(); drawList();
    }
    shell();
    load().catch((e) => toast('Could not load: ' + e.message));
    const t1 = setInterval(() => { if (!ed) load().catch(() => {}); }, 30000), t2 = setInterval(drawList, 15000);
    return () => { clearInterval(t1); clearInterval(t2); root.onclick = null; root.onkeydown = null; };
  },
};

// ========================================================== memory
export const memory = {
  mount(root) {
    const st = { lines: [], edit: -1 };
    root.innerHTML = frame('About you', `<div class="memcol"><div class="card scroll" id="ml"></div>
      <div class="cap"><div class="chips"><span class="muted sm">Examples:</span>
      <button class="chip-btn" data-act="ex" data-t="I focus best in the morning">I focus best in the morning</button><button class="chip-btn" data-act="ex" data-t="I like to do the hardest thing first">I like to do the hardest thing first</button></div>
      <div class="row gap"><input class="inp" id="mi" placeholder="Tell me something about you" maxlength="120">
      <button class="btn primary" data-act="add">${icon('plus', 18)}Save</button></div></div></div>
      <div class="sidecol"><div class="card"><div class="dh">HOW THIS WORKS</div>
      <p class="p">Only things you said yourself are kept. No guessing.</p><p class="p">The assistant uses these when it answers, and shows which line it used.</p>
      <p class="p">Every line can be edited or deleted. Deleted means forgotten.</p>
      <div class="grow"></div><button class="btn sm ghost danger" data-act="clear">Clear all</button></div></div>`, { cls: 'prow' });
    function draw() {
      $('#ml', root).innerHTML = st.lines.length ? st.lines.map((l, i) => st.edit === i
        ? `<div class="mrow"><input class="inp" id="ei" value="${esc(l)}" maxlength="120"><button class="btn sm primary" data-act="save" data-i="${i}">Save</button><button class="btn sm" data-act="cancel">Cancel</button></div>`
        : `<div class="mrow"><div class="mtxt">${esc(l)}</div><button class="ib" data-act="edit" data-i="${i}" aria-label="Edit">${icon('edit', 20)}</button>
           <button class="ib" data-act="del" data-i="${i}" aria-label="Delete">${icon('trash', 20)}</button></div>`).join('')
        : '<div class="empty"><div class="big">Nothing here yet</div><div class="muted">Tell me something below, or say "Remember: …" to the assistant.</div></div>';
    }
    async function add(text) { text = (text || '').trim(); if (!text) return toast('Type something first'); st.lines = (await api('/profile', 'POST', { text })).lines; $('#mi', root).value = ''; draw(); toast('Saved'); }
    root.onclick = async (e) => {
      const el = e.target.closest('[data-act]'); if (!el) return;
      const act = el.dataset.act, i = +el.dataset.i;
      try {
        if (act === 'add') await add($('#mi', root).value);
        else if (act === 'ex') await add(el.dataset.t);
        else if (act === 'edit') { st.edit = i; draw(); }
        else if (act === 'cancel') { st.edit = -1; draw(); }
        else if (act === 'save') { st.lines = (await api('/profile/' + i, 'PATCH', { text: $('#ei', root).value })).lines; st.edit = -1; draw(); }
        else if (act === 'del') { st.lines = (await api('/profile/' + i, 'DELETE')).lines; draw(); toast('Forgotten'); }
        else if (act === 'clear' && await confirmBox('Clear everything?', 'The assistant will forget everything you asked it to remember.', 'Clear', true)) { st.lines = (await api('/profile', 'DELETE')).lines; draw(); }
      } catch (err) { toast('Error: ' + err.message); }
    };
    root.onkeydown = (e) => { if (e.key === 'Enter' && e.target.id === 'mi') add(e.target.value).catch((x) => toast(x.message)); };
    api('/profile').then((r) => { st.lines = r.lines; draw(); }).catch((e) => toast('Could not load: ' + e.message));
    return () => { root.onclick = null; root.onkeydown = null; };
  },
};

function brainLine(cfg) {
  if (!cfg) return '—';
  const l = cfg.llm;
  if (!l.remote) return 'Offline rules (no language model)';
  const st = cfg.llm_status || {};
  const where = l.local ? 'Local on this Pi' : esc(l.provider);
  const state = st.last_ok === false ? ' · not answering' : st.warm ? '' : ' · loading';
  return `${where} · ${esc(l.model)}${state}`;
}
function brainNote(cfg) {
  if (!cfg) return '';
  const l = cfg.llm, st = cfg.llm_status || {};
  if (!l.remote) return 'Set LLM_PROVIDER=ollama in .env to use a model on the Pi';
  if (cfg.llm_last_error) return 'Last error: ' + esc(cfg.llm_last_error) + ' (using rules meanwhile)';
  const parts = ['Used for: ' + (l.use.length ? l.use.join(', ') : 'nothing')];
  if (st.last_ms != null) parts.push('last answer ' + (st.last_ms / 1000).toFixed(1) + ' s');
  if (st.rejected) parts.push(st.rejected + ' answer' + (st.rejected > 1 ? 's' : '') + ' with made-up numbers thrown away');
  return parts.join(' · ');
}

// ========================================================== device
const mb = (b) => (b == null ? '—' : b >= 2 ** 30 ? (b / 2 ** 30).toFixed(1) + ' GB' : Math.round(b / 2 ** 20) + ' MB');
export const device = {
  mount(root) {
    root.innerHTML = frame('Device', '<div class="devgrid" id="dg"></div>');
    let d = null, cfg = null;
    function bar(p, warn = 75) { return `<div class="bar"><i style="width:${Math.min(100, Math.max(0, p || 0))}%" class="${p >= warn ? 'hot' : ''}"></i></div>`; }
    function draw() {
      if (!d) return;
      const up = d.uptime_s, upS = up == null ? '—' : up >= 86400 ? Math.floor(up / 86400) + ' d ' + Math.floor((up % 86400) / 3600) + ' h' : up >= 3600 ? Math.floor(up / 3600) + ' h ' + Math.floor((up % 3600) / 60) + ' min' : Math.floor(up / 60) + ' min';
      const memUsed = d.mem_total ? Math.round((1 - d.mem_avail / d.mem_total) * 100) : null;
      const snd = !(S.state && S.state.sound === false);
      const pw = d.power ? (d.power.under_voltage_now ? ['Low now', 'bad'] : d.power.under_voltage_seen ? ['Was low', 'warn'] : ['OK', 'ok']) : ['—', ''];
      $('#dg', root).innerHTML = `
        <div class="stat"><div class="sl">TEMP</div><div class="sv">${d.temp_c == null ? '—' : d.temp_c + '°C'}</div>${bar(d.temp_c == null ? 0 : (d.temp_c - 30) / 55 * 100, 70)}</div>
        <div class="stat"><div class="sl">CPU</div><div class="sv">${d.cpu_pct == null ? '—' : d.cpu_pct + '%'}</div>${bar(d.cpu_pct)}</div>
        <div class="stat"><div class="sl">MEMORY</div><div class="sv">${mb(d.mem_avail)} <span class="dim">free</span></div>${bar(memUsed, 85)}</div>
        <div class="stat"><div class="sl">NETWORK</div><div class="sv ${d.online ? 'ok' : 'bad'}">${d.online ? 'Online' : 'Offline'}</div><div class="muted sm">${esc(d.ssid || '—')} · ${esc(d.ip || '—')}</div></div>
        <div class="stat"><div class="sl">POWER</div><div class="sv ${pw[1]}">${pw[0]}</div><div class="muted sm">${d.power ? 'Low power makes the screen flicker' : 'Only readable on the Pi'}</div></div>
        <div class="stat"><div class="sl">UPTIME</div><div class="sv">${upS}</div><div class="muted sm">${esc(d.hostname || '')}${d.model ? ' · ' + esc(d.model.replace('Raspberry Pi ', 'Pi ')) : ''}</div></div>
        <div class="stat wide"><div class="sl">BRAIN</div><div class="sv sm2">${brainLine(cfg)}</div>
          <div class="muted sm">${brainNote(cfg)}</div></div>
        <div class="stat wide"><div class="sl">SOUND</div><div class="row gap wrap">
          <button class="btn sm ${snd ? 'primary' : ''}" data-act="sound" aria-pressed="${snd}">${snd ? 'Sound on' : 'Muted'}</button>
          <button class="btn sm" data-act="sound-test">Test chime</button>
          <span class="muted sm">Chimes when a countdown ends and when you finish a task.</span></div></div>
        <div class="stat wide"><div class="sl">DATA</div><div class="row gap wrap"><button class="btn sm" data-act="samples">${S.state && S.state.sample_present ? 'Clear sample data' : 'Load sample data'}</button>
          <button class="btn sm" data-act="chat-clear">Clear chat history</button></div></div>`;
    }
    async function load() { d = await api('/device'); draw(); }
    root.onclick = async (e) => {
      const el = e.target.closest('[data-act]'); if (!el) return;
      try {
        if (el.dataset.act === 'samples') {
          const has = S.state && S.state.sample_present;
          if (!has || await confirmBox('Clear sample data?', 'Sample tasks, history and events are removed. Your own data stays.', 'Clear', true)) {
            await api(has ? '/sample/clear' : '/sample/load', 'POST'); S.state = await api('/state'); toast(has ? 'Sample data cleared' : 'Sample data loaded'); draw();
          }
        } else if (el.dataset.act === 'sound') {
          const on = !(S.state && S.state.sound === false);
          await api('/sound', 'POST', { on: !on }); S.state = await api('/state'); S.at = Date.now(); draw();
          toast(on ? 'Muted' : 'Sound on');
          if (!on) play('done');
        } else if (el.dataset.act === 'sound-test') { if (!play('timeup', { force: true })) toast('This browser cannot play sound');
        } else if (el.dataset.act === 'chat-clear') { await api('/chat', 'DELETE'); toast('Chat history cleared'); }
      } catch (err) { toast('Error: ' + err.message); }
    };
    api('/settings').then((c) => { cfg = c; draw(); }).catch(() => {});
    load().catch((e) => toast('Could not load: ' + e.message));
    const t = setInterval(() => load().catch(() => {}), 3000);
    return () => { clearInterval(t); root.onclick = null; };
  },
};
