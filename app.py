"""Desk assistant backend: Flask JSON API + static single-page UI.

Run:  python3 app.py        (reads .env, serves http://127.0.0.1:5000)
"""
import datetime as dt
import json
import math
import threading
import time
from pathlib import Path

from flask import Flask, jsonify, request, send_from_directory

from core import brain, config, db, device, ics, logic, seed
from core.profile import Profile

ROOT = Path(__file__).resolve().parent
KIND_LABEL = {
    "start_in_time": "start-before-event reminders", "tight": "short-on-time reminders",
    "not_enough": "not-enough-time reminders", "no_estimate": "missing-estimate reminders",
    "due_today": "due-today reminders", "overdue": "overdue reminders", "next_task": "next-task reminders",
}
MUTE_PREFIX = "Don't send me "
LEGACY_MUTE = {  # lines written by the earlier Chinese UI still count
    "不要再提醒：日程前的开工提醒": "start_in_time", "不要再提醒：时间紧张提醒": "tight",
    "不要再提醒：时间不够提醒": "not_enough", "不要再提醒：缺少估时提醒": "no_estimate",
    "不要再提醒：今天截止提醒": "due_today", "不要再提醒：过期提醒": "overdue", "不要再提醒：下一件事提醒": "next_task",
}


def create_app(data_dir=None, now_fn=None):
    config.load_env()
    ddir = Path(data_dir) if data_dir else config.data_dir()
    store = db.Store(ddir / "assistant.db")
    profile = Profile(ddir / "profile.md")
    now = now_fn or dt.datetime.now
    app = Flask(__name__, static_folder=str(ROOT / "static"), static_url_path="/static")
    app.config["SEND_FILE_MAX_AGE_DEFAULT"] = 0  # always revalidate: after an update the kiosk must not show old JS
    dev_cache = {"ts": 0.0, "v": None}

    c0 = config.llm_config()
    if c0["local"] and brain.remote(c0) and not app.testing and config.get("LLM_WARMUP", "1") != "0":
        threading.Thread(target=brain.warmup, args=(c0,), daemon=True).start()

    if store.get_setting("seeded") is None:
        seed.load_samples(store, now())
        store.set_setting("seeded", "1")

    # ------------------------------------------------------------ helpers
    def cfg():
        return config.llm_config()

    def get_device(ttl=5):
        if time.time() - dev_cache["ts"] > ttl or dev_cache["v"] is None:
            dev_cache.update(ts=time.time(), v=device.snapshot())
        return dev_cache["v"]

    def samples_on():
        return store.get_setting("sample_events", "1") != "0" and config.get("SAMPLE_EVENTS", "1") != "0"

    def local_events(n):
        out = []
        for r in store.list_events():
            e = {"id": r["id"], "title": r["title"], "start": logic.parse_iso(r["start"]),
                 "end": logic.parse_iso(r["end"]), "all_day": bool(r["all_day"]), "source": "local"}
            if e["end"] > n - dt.timedelta(hours=12):
                out.append(e)
        return out

    def get_events(n):
        """Google (read-only) + events added on the Pi (editable) + samples until cleared."""
        url = config.get("ICS_URL")
        info = {"source": "sample", "error": None, "google": bool(url)}
        evs = []
        if url:
            try:
                evs = [{**e, "source": "google"} for e in ics.parse_ics(ics.fetch(url), n)]
                info["source"] = "ics"
            except Exception as e:  # noqa: BLE001
                info["error"] = str(e)[:100]
        loc = local_events(n)
        evs += loc
        if loc and info["source"] == "sample":
            info["source"] = "local"
        if not url and samples_on():
            evs += [{**e, "source": "sample"} for e in seed.sample_events(n)]
        evs.sort(key=lambda e: (e["start"], e["title"]))
        info["has_samples"] = any(e.get("source") == "sample" for e in evs)
        return evs, info

    def ev_json(e):
        return {"id": e.get("id"), "title": e["title"], "start": e["start"].strftime(logic.ISO),
                "end": e["end"].strftime(logic.ISO), "all_day": e.get("all_day", False),
                "source": e.get("source", "sample"), "editable": e.get("source") == "local",
                "sample": e.get("source") == "sample"}

    def read_event(d):
        """Validate an event body -> (title, start, end, all_day). Raises ValueError."""
        title = " ".join(str(d.get("title", "")).split())[:80]
        if not title:
            raise ValueError("title required")
        all_day = bool(d.get("all_day"))
        day = dt.date.fromisoformat(str(d.get("date", "")))
        if all_day:
            s = dt.datetime.combine(day, dt.time())
            return title, s, s + dt.timedelta(days=1), True
        hh, mm = (int(x) for x in str(d.get("time", "")).split(":")[:2])
        s = dt.datetime.combine(day, dt.time(hh, mm))
        raw = d.get("duration_min")
        mins = 60 if raw in (None, "") else int(raw)
        if not 5 <= mins <= 24 * 60:
            raise ValueError("duration out of range")
        return title, s, s + dt.timedelta(minutes=mins), False

    def task_view(t, history, n):
        return {**t, "sample": t["source"] == "sample", "est": logic.estimate(t["est_user_min"], history),
                "elapsed_sec": logic.elapsed_sec(t, n), "running": bool(t.get("timer_started_at")),
                "due_label": logic.due_label(t["due"], n.date())}

    def all_task_views(n):
        hist = store.history()
        return [task_view(t, hist, n) for t in store.list_tasks()]

    def muted_kinds():
        inv = {MUTE_PREFIX + v: k for k, v in KIND_LABEL.items()}
        inv.update(LEGACY_MUTE)
        return {inv[l] for l in profile.lines() if l in inv}

    def snooze_until():
        s = store.get_setting("snooze_until")
        try:
            return logic.parse_iso(s) if s else None
        except ValueError:
            return None

    def bad(msg, code=400):
        return jsonify({"error": msg}), code

    # ---- countdown (optional task) and sound
    CD_MIN, CD_MAX = 5, 120

    def start_task_timer(tid, n):
        for o in store.list_tasks("pending"):  # only one timer at a time
            if o["id"] != tid and o.get("timer_started_at"):
                store.update_task(o["id"], timer_accum_sec=logic.elapsed_sec(o, n), timer_started_at=None)
        t = store.get_task(tid)
        if t and not t.get("timer_started_at"):
            store.update_task(tid, timer_started_at=db.now_iso(n))

    def pause_task_timer(tid, n):
        t = store.get_task(tid)
        if t and t.get("timer_started_at"):
            store.update_task(tid, timer_accum_sec=logic.elapsed_sec(t, n), timer_started_at=None)

    def get_countdown(n):
        raw = store.get_setting("countdown")
        if not raw:
            return None
        try:
            cd = json.loads(raw)
            start = dt.datetime.strptime(cd["start"], logic.ISO)
        except (ValueError, KeyError, TypeError):
            return None
        tid = cd.get("task_id")
        t = store.get_task(tid) if tid else None
        if tid and (not t or t["status"] != "pending"):
            tid, t = None, None
        return {"start": cd["start"], "dur_sec": int(cd["dur_sec"]), "task_id": tid,
                "task_title": t["title"] if t else None,
                "remaining_sec": int(cd["dur_sec"] - (n - start).total_seconds())}

    def clear_countdown_for(tid):
        raw = store.get_setting("countdown")
        if raw and tid is not None:
            try:
                if json.loads(raw).get("task_id") == tid:
                    store.set_setting("countdown", "")
            except ValueError:
                pass

    def cd_minutes():
        try:
            return max(CD_MIN, min(CD_MAX, int(store.get_setting("cd_minutes", "25"))))
        except ValueError:
            return 25

    def sound_on():
        return store.get_setting("sound", "1") != "0"

    def validate_est(v):
        if v in (None, ""):
            return None
        v = int(v)
        if not 1 <= v <= 1440:
            raise ValueError("est out of range")
        return v

    def validate_due(v):
        if not v:
            return None
        return dt.date.fromisoformat(str(v)).isoformat()

    # ---------------------------------------------------------------- auth
    @app.before_request
    def guard():
        token = config.get("ACCESS_TOKEN")
        if not token or not request.path.startswith("/api/"):
            return None
        if request.remote_addr in ("127.0.0.1", "::1"):
            return None
        if request.headers.get("X-Token") == token or request.args.get("token") == token:
            return None
        return bad("unauthorized", 401)

    @app.after_request
    def nocache(resp):
        if not request.path.startswith("/api/"):
            resp.headers["Cache-Control"] = "no-store"
        return resp

    # --------------------------------------------------------------- pages
    @app.get("/")
    def index():
        return send_from_directory(app.static_folder, "index.html")

    # --------------------------------------------------------------- state
    @app.get("/api/state")
    def state():
        n = now()
        evs, einfo = get_events(n)
        tasks = store.list_tasks()
        hist = store.history()
        nd = logic.build_nudge(tasks, evs, n, hist, snooze_until(), muted_kinds())
        ev = logic.next_event(evs, n)
        dev = get_device()
        running = next((t for t in tasks if t.get("timer_started_at")), None)
        c = cfg()
        return jsonify({
            "now": n.strftime(logic.ISO),
            "mode": brain.mode_info(c, dev["online"]),
            "nudge": nd,
            "next_event": ({**ev_json(ev), "minutes": int((ev["start"] - n).total_seconds() // 60)} if ev else None),
            "events_source": einfo,
            "pending_count": sum(1 for t in tasks if t["status"] == "pending"),
            "top_tasks": [{"id": t["id"], "title": t["title"], "running": bool(t.get("timer_started_at")),
                           "due_label": logic.due_label(t["due"], n.date()), "sample": t["source"] == "sample"}
                          for t in sorted((x for x in tasks if x["status"] == "pending"),
                                          key=lambda x: (x["due"] is None, x["due"] or "9999", x["id"]))[:4]],
            "running_task": ({"id": running["id"], "title": running["title"],
                              "elapsed_sec": logic.elapsed_sec(running, n)} if running else None),
            "profile_count": len(profile.lines()),
            "device": {"temp_c": dev["temp_c"], "online": dev["online"], "cpu_pct": dev["cpu_pct"]},
            "sample_present": store.count_samples() > 0 or einfo["has_samples"],
            "event_days": sorted({e["start"].date().isoformat() for e in evs}),
            "countdown": get_countdown(n),
            "cd_minutes": cd_minutes(),
            "sound": sound_on(),
        })

    # --------------------------------------------------------------- tasks
    @app.get("/api/tasks")
    def tasks_list():
        return jsonify({"tasks": all_task_views(now())})

    @app.post("/api/tasks")
    def tasks_add():
        d = request.get_json(silent=True) or {}
        title = " ".join(str(d.get("title", "")).split())[:120]
        if not title:
            return bad("title required")
        try:
            tid = store.add_task(title, validate_due(d.get("due")), validate_est(d.get("est_user_min")))
        except ValueError:
            return bad("invalid due or estimate")
        return jsonify({"task": task_view(store.get_task(tid), store.history(), now())}), 201

    @app.patch("/api/tasks/<int:tid>")
    def tasks_patch(tid):
        if not store.get_task(tid):
            return bad("not found", 404)
        d = request.get_json(silent=True) or {}
        fields = {}
        try:
            if "title" in d:
                t = " ".join(str(d["title"]).split())[:120]
                if not t:
                    return bad("title required")
                fields["title"] = t
            if "due" in d:
                fields["due"] = validate_due(d["due"])
            if "est_user_min" in d:
                fields["est_user_min"] = validate_est(d["est_user_min"])
            if "subtasks" in d:
                fields["subtasks"] = [{"text": str(s.get("text", ""))[:60], "done": bool(s.get("done"))}
                                      for s in d["subtasks"] if str(s.get("text", "")).strip()][:12]
        except (ValueError, AttributeError, TypeError):
            return bad("invalid field")
        store.update_task(tid, **fields)
        return jsonify({"task": task_view(store.get_task(tid), store.history(), now())})

    @app.delete("/api/tasks/<int:tid>")
    def tasks_delete(tid):
        clear_countdown_for(tid)
        store.delete_task(tid)
        return jsonify({"ok": True})

    @app.post("/api/tasks/<int:tid>/timer")
    def tasks_timer(tid):
        t = store.get_task(tid)
        if not t or t["status"] != "pending":
            return bad("not found", 404)
        action = (request.get_json(silent=True) or {}).get("action")
        n = now()
        if action == "start":
            start_task_timer(tid, n)
        elif action == "pause":
            pause_task_timer(tid, n)
        else:
            return bad("action must be start or pause")
        return jsonify({"task": task_view(store.get_task(tid), store.history(), n)})

    @app.post("/api/tasks/<int:tid>/complete")
    def tasks_complete(tid):
        t = store.get_task(tid)
        if not t:
            return bad("not found", 404)
        n = now()
        body = request.get_json(silent=True) or {}
        el = logic.elapsed_sec(t, n)
        actual = None
        if body.get("actual_min") not in (None, ""):
            try:
                actual = max(1, min(1440, int(body["actual_min"])))
            except (TypeError, ValueError):
                return bad("invalid actual_min")
        elif body.get("use_timer", True) and el >= 30:
            actual = max(1, math.ceil(el / 60))
        store.update_task(tid, status="done", done_at=db.now_iso(n), timer_started_at=None,
                          timer_accum_sec=el, actual_min=actual)
        clear_countdown_for(tid)
        return jsonify({"task": task_view(store.get_task(tid), store.history(), n),
                        "recorded_min": actual, "had_timer": el >= 30})

    @app.post("/api/tasks/<int:tid>/reopen")
    def tasks_reopen(tid):
        if not store.get_task(tid):
            return bad("not found", 404)
        store.update_task(tid, status="pending", done_at=None, actual_min=None,
                          timer_started_at=None, timer_accum_sec=0)
        return jsonify({"task": task_view(store.get_task(tid), store.history(), now())})

    @app.post("/api/tasks/<int:tid>/breakdown")
    def tasks_breakdown(tid):
        t = store.get_task(tid)
        if not t:
            return bad("not found", 404)
        steps, mode = brain.breakdown(t["title"], cfg())
        return jsonify({"steps": steps, "mode": mode})

    # ------------------------------------------------------------- capture
    @app.post("/api/capture")
    def capture():
        text = " ".join(str((request.get_json(silent=True) or {}).get("text", "")).split())[:300]
        if not text:
            return bad("text required")
        n = now()
        prop, mode = brain.parse_capture(text, n.date(), cfg())
        est = logic.estimate(prop["est_min"], store.history()) if prop["est_min"] else None
        prop.update(raw=text, mode=mode, estimate=est, due_label=logic.due_label(prop["due"], n.date()))
        return jsonify({"proposal": prop})

    # ---------------------------------------------------------------- chat
    @app.post("/api/chat")
    def chat():
        msg = " ".join(str((request.get_json(silent=True) or {}).get("message", "")).split())[:400]
        if not msg:
            return bad("message required")
        n = now()
        evs, _ = get_events(n)
        ctx = {"now": n, "tasks": all_task_views(n), "events": evs, "profile": profile.lines(),
               "history": store.history(), "device": get_device()}
        out = brain.reply(msg, ctx, cfg())
        if out["intent"] == "breakdown" and out["actions"]:
            a = out["actions"][0]
            task = store.get_task(a["task_id"])
            steps, _m = brain.breakdown(task["title"], cfg())
            out["actions"] = [{"type": "apply_breakdown", "task_id": task["id"], "steps": steps, "label": "Use these steps"}]
            out["reply"] = f"\"{task['title']}\" could be: " + "; ".join(f"{i + 1}. {s}" for i, s in enumerate(steps)) + ". Use these steps?"
        store.add_chat("user", msg)
        store.add_chat("assistant", out["reply"], {"sources": out["sources"], "actions": out["actions"], "mode": out["mode"]})
        out["mode_info"] = brain.mode_info(cfg(), get_device()["online"])
        return jsonify(out)

    @app.get("/api/chat")
    def chat_history():
        return jsonify({"messages": store.list_chat(30)})

    @app.delete("/api/chat")
    def chat_clear():
        store.clear_chat()
        return jsonify({"ok": True})

    # --------------------------------------------------------------- nudge
    @app.post("/api/nudge/snooze")
    def nudge_snooze():
        mins = int((request.get_json(silent=True) or {}).get("minutes", 30))
        store.set_setting("snooze_until", db.now_iso(now() + dt.timedelta(minutes=max(1, min(480, mins)))))
        return jsonify({"ok": True})

    @app.post("/api/nudge/mute")
    def nudge_mute():
        kind = (request.get_json(silent=True) or {}).get("kind")
        if kind not in KIND_LABEL:
            return bad("unknown kind")
        profile.add(MUTE_PREFIX + KIND_LABEL[kind])
        return jsonify({"ok": True, "lines": profile.lines()})

    # ------------------------------------------------------------- profile
    @app.get("/api/profile")
    def profile_get():
        return jsonify({"lines": profile.lines()})

    @app.post("/api/profile")
    def profile_add():
        text = str((request.get_json(silent=True) or {}).get("text", "")).strip()
        if not text:
            return bad("text required")
        return jsonify({"lines": profile.add(text)})

    @app.patch("/api/profile/<int:idx>")
    def profile_edit(idx):
        text = str((request.get_json(silent=True) or {}).get("text", "")).strip()
        return jsonify({"lines": profile.update(idx, text)})

    @app.delete("/api/profile/<int:idx>")
    def profile_del(idx):
        return jsonify({"lines": profile.delete(idx)})

    @app.delete("/api/profile")
    def profile_clear():
        return jsonify({"lines": profile.clear()})

    # -------------------------------------------------- events / device etc
    @app.get("/api/events")
    def events():
        n = now()
        evs, info = get_events(n)
        return jsonify({"events": [ev_json(e) for e in evs if e["end"] > n - dt.timedelta(hours=3)],
                        "info": info, "now": n.strftime(logic.ISO)})

    @app.post("/api/events")
    def events_add():
        try:
            title, s0, e0, ad = read_event(request.get_json(silent=True) or {})
        except (ValueError, TypeError):
            return bad("need a title, a date (YYYY-MM-DD) and a time (HH:MM)")
        eid = store.add_event(title, db.now_iso(s0), db.now_iso(e0), ad)
        return jsonify({"event": ev_json({"id": eid, "title": title, "start": s0, "end": e0, "all_day": ad,
                                          "source": "local"})}), 201

    @app.patch("/api/events/<int:eid>")
    def events_patch(eid):
        if not store.get_event(eid):
            return bad("not found", 404)
        try:
            title, s0, e0, ad = read_event(request.get_json(silent=True) or {})
        except (ValueError, TypeError):
            return bad("need a title, a date (YYYY-MM-DD) and a time (HH:MM)")
        store.update_event(eid, title, db.now_iso(s0), db.now_iso(e0), ad)
        return jsonify({"event": ev_json({"id": eid, "title": title, "start": s0, "end": e0, "all_day": ad,
                                          "source": "local"})})

    @app.delete("/api/events/<int:eid>")
    def events_delete(eid):
        store.delete_event(eid)
        return jsonify({"ok": True})

    @app.get("/api/device")
    def device_info():
        return jsonify(get_device(ttl=2))

    @app.post("/api/sample/load")
    def sample_load():
        if store.count_samples() == 0:
            seed.load_samples(store, now())
        store.set_setting("sample_events", "1")
        return jsonify({"ok": True})

    @app.post("/api/sample/clear")
    def sample_clear():
        store.delete_samples()
        store.set_setting("sample_events", "0")
        return jsonify({"ok": True})

    @app.post("/api/countdown")
    def countdown():
        """start {minutes, task_id?} | extend | stop {pause_task?: bool}. Time spent on a task is still
        recorded by the task's own timer, so estimates learn from countdowns too."""
        d = request.get_json(silent=True) or {}
        n = now()
        if d.get("action") == "start":
            try:
                mins = int(d.get("minutes", cd_minutes()))
            except (TypeError, ValueError):
                return bad("invalid minutes")
            if not CD_MIN <= mins <= CD_MAX:
                return bad(f"minutes must be {CD_MIN}-{CD_MAX}")
            tid = d.get("task_id")
            if tid not in (None, ""):
                try:
                    tid = int(tid)
                except (TypeError, ValueError):
                    return bad("invalid task_id")
                t = store.get_task(tid)
                if not t or t["status"] != "pending":
                    return bad("task not found", 404)
                start_task_timer(tid, n)
            else:
                tid = None
            store.set_setting("cd_minutes", str(mins))
            store.set_setting("countdown", json.dumps({"start": n.strftime(logic.ISO), "dur_sec": mins * 60,
                                                       "task_id": tid}))
        elif d.get("action") == "extend":  # +5 min; after time's up, 5 min from now
            raw = store.get_setting("countdown")
            if not raw:
                return bad("no countdown running", 409)
            cd = json.loads(raw)
            el = (n - dt.datetime.strptime(cd["start"], logic.ISO)).total_seconds()
            cd["dur_sec"] = int(max(cd["dur_sec"], el) + 300)
            store.set_setting("countdown", json.dumps(cd))
        elif d.get("action") == "stop":
            cd = get_countdown(n)
            if cd and cd["task_id"] and d.get("pause_task"):
                pause_task_timer(cd["task_id"], n)
            store.set_setting("countdown", "")
        else:
            return bad("action must be start, extend or stop")
        return jsonify({"countdown": get_countdown(n), "cd_minutes": cd_minutes()})

    @app.post("/api/sound")
    def sound():
        on = bool((request.get_json(silent=True) or {}).get("on"))
        store.set_setting("sound", "1" if on else "0")
        return jsonify({"sound": on})

    @app.get("/api/settings")
    def settings():
        c = cfg()
        return jsonify({"llm": {"provider": c["provider"], "model": c["model"], "remote": brain.remote(c),
                                "local": c["local"], "use": sorted(c["use"]), "timeout": c["timeout"]},
                        "llm_status": {k: brain.STATUS[k] for k in ("last_ok", "last_ms", "rejected", "warm")},
                        "has_ics": bool(config.get("ICS_URL")), "token_set": bool(config.get("ACCESS_TOKEN")),
                        "llm_last_error": brain.STATUS["last_error"]})

    return app


if __name__ == "__main__":
    config.load_env()
    create_app().run(host=config.get("HOST", "127.0.0.1"), port=int(config.get("PORT", "5000")),
                     threaded=True)
