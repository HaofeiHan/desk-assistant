import datetime as dt
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import create_app  # noqa: E402


class Clock:
    def __init__(self):
        self.t = dt.datetime(2026, 12, 6, 12, 4)

    def __call__(self):
        return self.t


@pytest.fixture()
def env(tmp_path, monkeypatch):
    for k in ("LLM_PROVIDER", "ICS_URL", "ACCESS_TOKEN", "SAMPLE_EVENTS"):
        monkeypatch.delenv(k, raising=False)
    clock = Clock()
    app = create_app(data_dir=tmp_path, now_fn=clock)
    return app.test_client(), clock


def j(r):
    return r.get_json()


def test_seeded_samples_are_flagged_and_clearable(env):
    c, _ = env
    tasks = j(c.get("/api/tasks"))["tasks"]
    assert tasks and all(t["sample"] for t in tasks)
    assert j(c.get("/api/state"))["sample_present"] is True
    c.post("/api/sample/clear")
    assert j(c.get("/api/tasks"))["tasks"] == []
    assert j(c.get("/api/state"))["sample_present"] is False
    c.post("/api/sample/load")
    assert len(j(c.get("/api/tasks"))["tasks"]) == 12


def test_state_has_nudge_and_next_event(env):
    c, _ = env
    s = j(c.get("/api/state"))
    assert s["next_event"]["title"] == "Class" and s["next_event"]["sample"] is True
    assert s["nudge"]["kind"] in ("start_in_time", "tight", "not_enough")
    assert s["mode"]["mode"] == "demo"


def test_capture_then_add_then_timer_and_complete(env):
    c, clock = env
    c.post("/api/sample/clear")
    p = j(c.post("/api/capture", json={"text": "Finish README by Tuesday, about 30 minutes"}))["proposal"]
    assert p["title"] == "Finish README" and p["est_min"] == 30 and p["due"] == "2026-12-08"
    assert p["due_label"] == "Tue"
    t = j(c.post("/api/tasks", json={"title": p["title"], "due": p["due"], "est_user_min": 30}))["task"]
    assert t["est"]["enough"] is False  # no history yet: no fake personalization
    c.post(f"/api/tasks/{t['id']}/timer", json={"action": "start"})
    clock.t += dt.timedelta(minutes=41, seconds=10)
    t2 = j(c.get("/api/tasks"))["tasks"][0]
    assert t2["running"] and t2["elapsed_sec"] == 41 * 60 + 10
    done = j(c.post(f"/api/tasks/{t['id']}/complete", json={}))
    assert done["recorded_min"] == 42 and done["task"]["status"] == "done"


def test_only_one_timer_runs(env):
    c, _ = env
    a = j(c.post("/api/tasks", json={"title": "a"}))["task"]["id"]
    b = j(c.post("/api/tasks", json={"title": "b"}))["task"]["id"]
    c.post(f"/api/tasks/{a}/timer", json={"action": "start"})
    c.post(f"/api/tasks/{b}/timer", json={"action": "start"})
    by = {t["id"]: t for t in j(c.get("/api/tasks"))["tasks"]}
    assert by[b]["running"] and not by[a]["running"]


def test_complete_without_timer_records_nothing_unless_given(env):
    c, _ = env
    a = j(c.post("/api/tasks", json={"title": "a", "est_user_min": 20}))["task"]["id"]
    assert j(c.post(f"/api/tasks/{a}/complete", json={}))["recorded_min"] is None
    b = j(c.post("/api/tasks", json={"title": "b", "est_user_min": 20}))["task"]["id"]
    assert j(c.post(f"/api/tasks/{b}/complete", json={"actual_min": 33}))["recorded_min"] == 33


def test_validation(env):
    c, _ = env
    assert c.post("/api/tasks", json={"title": ""}).status_code == 400
    assert c.post("/api/tasks", json={"title": "x", "est_user_min": 99999}).status_code == 400
    assert c.post("/api/tasks", json={"title": "x", "due": "tomorrow"}).status_code == 400
    assert c.patch("/api/tasks/9999", json={"title": "x"}).status_code == 404


def test_chat_plan_uses_sources_and_numbers_from_code(env):
    c, _ = env
    r = j(c.post("/api/chat", json={"message": "What should I do this afternoon?"}))
    assert r["intent"] == "plan" and r["mode"] == "demo"
    assert "Write README" in r["reply"] and "about 40 min" in r["reply"]  # 30 * median 1.4 = 42 -> 40
    assert {s["kind"] for s in r["sources"]} >= {"schedule", "tasks"}


def test_chat_remember_needs_confirmation_and_profile_roundtrip(env):
    c, _ = env
    r = j(c.post("/api/chat", json={"message": "Remember: I focus best in the morning"}))
    assert r["actions"][0]["text"] == "I focus best in the morning"
    assert r["actions"][0]["type"] == "remember"
    assert j(c.get("/api/profile"))["lines"] == []  # nothing written until confirmed
    j(c.post("/api/profile", json={"text": r["actions"][0]["text"]}))
    r2 = j(c.post("/api/chat", json={"message": "What should I do first?"}))
    assert any(s["kind"] == "memory" for s in r2["sources"])
    c.delete("/api/profile/0")
    assert j(c.get("/api/profile"))["lines"] == []


def test_mute_nudge_is_a_visible_profile_line(env):
    c, _ = env
    kind = j(c.get("/api/state"))["nudge"]["kind"]
    c.post("/api/nudge/mute", json={"kind": kind})
    assert any(l.startswith("Don't send me ") for l in j(c.get("/api/profile"))["lines"])
    assert j(c.get("/api/state"))["nudge"] is None or j(c.get("/api/state"))["nudge"]["kind"] != kind
    c.delete("/api/profile")  # deleting the line un-mutes
    assert j(c.get("/api/state"))["nudge"]["kind"] == kind


def test_snooze(env):
    c, clock = env
    c.post("/api/nudge/snooze", json={"minutes": 30})
    assert j(c.get("/api/state"))["nudge"] is None
    clock.t += dt.timedelta(minutes=31)
    assert j(c.get("/api/state"))["nudge"] is not None


def test_breakdown_proposal_not_saved_until_applied(env):
    c, _ = env
    tid = j(c.get("/api/tasks"))["tasks"][0]["id"]
    steps = j(c.post(f"/api/tasks/{tid}/breakdown"))["steps"]
    assert len(steps) >= 3
    assert j(c.get("/api/tasks"))["tasks"][0]["subtasks"] == []
    c.patch(f"/api/tasks/{tid}", json={"subtasks": [{"text": s, "done": False} for s in steps]})
    assert len(j(c.get("/api/tasks"))["tasks"][0]["subtasks"]) == len(steps)


def test_access_token_required_for_remote_clients(tmp_path, monkeypatch):
    monkeypatch.setenv("ACCESS_TOKEN", "s3cret")
    app = create_app(data_dir=tmp_path, now_fn=Clock())
    c = app.test_client()
    r = c.get("/api/state", environ_overrides={"REMOTE_ADDR": "192.168.1.9"})
    assert r.status_code == 401
    r = c.get("/api/state?token=s3cret", environ_overrides={"REMOTE_ADDR": "192.168.1.9"})
    assert r.status_code == 200
    assert c.get("/api/state", environ_overrides={"REMOTE_ADDR": "127.0.0.1"}).status_code == 200


def test_offline_llm_falls_back_and_says_so(tmp_path, monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "openai_compat")
    monkeypatch.setenv("LLM_API_KEY", "x")
    monkeypatch.setenv("LLM_BASE_URL", "http://127.0.0.1:9/v1")  # nothing listens here
    monkeypatch.setenv("LLM_USE", "capture,breakdown,chat")
    monkeypatch.setenv("LLM_WARMUP", "0")
    app = create_app(data_dir=tmp_path, now_fn=Clock())
    r = j(app.test_client().post("/api/chat", json={"message": "What should I do first today?"}))
    assert r["mode"] == "offline" and "Write README" in r["reply"]


def test_chinese_input_still_understood(env):
    c, _ = env
    r = j(c.post("/api/chat", json={"message": "我下午该先做什么？"}))
    assert r["intent"] == "plan" and "Write README" in r["reply"]
    p = j(c.post("/api/capture", json={"text": "周二前写完 README，大概 30 分钟"}))["proposal"]
    assert p["title"] == "写 README" and p["due"] == "2026-12-08"


# ------------------------------------------------------------- local events
def test_local_events_add_edit_delete(env):
    c, _ = env
    body = {"title": "Dentist", "date": "2026-12-06", "time": "13:00", "duration_min": 45}
    ev = j(c.post("/api/events", json=body))["event"]
    assert ev["editable"] and ev["source"] == "local" and ev["end"] == "2026-12-06T13:45:00"
    s = j(c.get("/api/state"))
    assert s["next_event"]["title"] == "Dentist"  # 13:00 is before the 15:00 sample class
    evs = j(c.get("/api/events"))["events"]
    assert any(e["title"] == "Dentist" and e["editable"] for e in evs)
    assert all(not e["editable"] for e in evs if e["source"] != "local")
    body.update(title="Dentist (moved)", time="16:30")
    ev2 = j(c.patch(f"/api/events/{ev['id']}", json=body))["event"]
    assert ev2["start"] == "2026-12-06T16:30:00" and ev2["title"] == "Dentist (moved)"
    c.delete(f"/api/events/{ev['id']}")
    assert not any(e["source"] == "local" for e in j(c.get("/api/events"))["events"])


def test_local_event_all_day_and_validation(env):
    c, _ = env
    ev = j(c.post("/api/events", json={"title": "Demo day", "date": "2026-12-09", "all_day": True}))["event"]
    assert ev["all_day"] and ev["start"] == "2026-12-09T00:00:00" and ev["end"] == "2026-12-10T00:00:00"
    assert c.post("/api/events", json={"title": "", "date": "2026-12-09", "time": "10:00"}).status_code == 400
    assert c.post("/api/events", json={"title": "x", "date": "tomorrow", "time": "10:00"}).status_code == 400
    assert c.post("/api/events", json={"title": "x", "date": "2026-12-09", "time": "25:00"}).status_code == 400
    assert c.post("/api/events", json={"title": "x", "date": "2026-12-09", "time": "10:00", "duration_min": 0}).status_code == 400
    assert c.patch("/api/events/999", json={"title": "x", "date": "2026-12-09", "time": "10:00"}).status_code == 404


def test_clearing_samples_also_hides_sample_events(env):
    c, _ = env
    assert any(e["sample"] for e in j(c.get("/api/events"))["events"])
    c.post("/api/sample/clear")
    evs = j(c.get("/api/events"))["events"]
    assert not any(e["sample"] for e in evs)
    assert j(c.get("/api/state"))["sample_present"] is False
    c.post("/api/events", json={"title": "Mine", "date": "2026-12-07", "time": "09:00"})
    assert [e["title"] for e in j(c.get("/api/events"))["events"]] == ["Mine"]  # local events survive
    c.post("/api/sample/load")
    assert any(e["sample"] for e in j(c.get("/api/events"))["events"])


def test_room_assets_are_served(env):
    c, _ = env
    for f in ("img/room.png", "img/wall_day.png", "img/wall_night.png", "img/note_green.png", "img/note_pink.png",
              "img/note_blue.png", "img/note_yellow.png", "fonts/patrick-hand-latin-400-normal.woff2", "js/scene.js"):
        r = c.get("/static/" + f)
        assert r.status_code == 200, f
        assert len(r.data) > 1000, f


def test_countdown_without_task_counts_down_and_stops(env):
    c, clock = env
    r = c.post("/api/countdown", json={"action": "start", "minutes": 30})
    assert r.status_code == 200 and j(r)["countdown"]["remaining_sec"] == 1800
    assert j(r)["countdown"]["task_id"] is None
    clock.t += dt.timedelta(minutes=31)
    cd = j(c.get("/api/state"))["countdown"]
    assert cd["remaining_sec"] == -60  # overtime keeps counting until stopped
    assert j(c.get("/api/state"))["cd_minutes"] == 30
    c.post("/api/countdown", json={"action": "stop"})
    assert j(c.get("/api/state"))["countdown"] is None


def test_countdown_limits(env):
    c, _ = env
    for m in (0, 4, 121, "x"):
        assert c.post("/api/countdown", json={"action": "start", "minutes": m}).status_code == 400
    assert c.post("/api/countdown", json={"action": "start", "minutes": 25, "task_id": 9999}).status_code == 404
    assert c.post("/api/countdown", json={"action": "nope"}).status_code == 400


def test_countdown_with_task_records_time_and_clears_on_done(env):
    c, clock = env
    tid = j(c.post("/api/tasks", json={"title": "Focus thing", "est_user_min": 20}))["task"]["id"]
    j(c.post("/api/countdown", json={"action": "start", "minutes": 25, "task_id": tid}))
    st = j(c.get("/api/state"))
    assert st["countdown"]["task_title"] == "Focus thing" and st["running_task"]["id"] == tid
    clock.t += dt.timedelta(minutes=27)
    r = j(c.post(f"/api/tasks/{tid}/complete", json={}))
    assert r["recorded_min"] == 27
    assert j(c.get("/api/state"))["countdown"] is None


def test_countdown_stop_can_pause_task(env):
    c, clock = env
    tid = j(c.post("/api/tasks", json={"title": "Read"}))["task"]["id"]
    c.post("/api/countdown", json={"action": "start", "minutes": 10, "task_id": tid})
    clock.t += dt.timedelta(minutes=4)
    c.post("/api/countdown", json={"action": "stop", "pause_task": True})
    st = j(c.get("/api/state"))
    assert st["countdown"] is None and st["running_task"] is None


def test_sound_toggle(env):
    c, _ = env
    assert j(c.get("/api/state"))["sound"] is True
    c.post("/api/sound", json={"on": False})
    assert j(c.get("/api/state"))["sound"] is False


def test_countdown_extend(env):
    c, clock = env
    assert c.post("/api/countdown", json={"action": "extend"}).status_code == 409
    c.post("/api/countdown", json={"action": "start", "minutes": 10})
    c.post("/api/countdown", json={"action": "extend"})
    assert j(c.get("/api/state"))["countdown"]["remaining_sec"] == 900
    clock.t += dt.timedelta(minutes=20)  # 5 min over
    c.post("/api/countdown", json={"action": "extend"})
    assert j(c.get("/api/state"))["countdown"]["remaining_sec"] == 300
