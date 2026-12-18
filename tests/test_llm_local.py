"""A model served on this Pi (Ollama): fake server that behaves well, too slowly, or makes up numbers."""
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from app import create_app
from core import brain, config
from tests.test_api import Clock, j

MODE = {"kind": "ok"}


class FakeOllama(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        system = body["messages"][0]["content"]
        kind = MODE["kind"]
        if kind == "slow":
            time.sleep(2.5)
        if "to-do title" in system:
            out = "Finish README in 45 min" if kind == "liar" else '"Finish the README."'
        elif "steps" in system:
            out = "1. Open the repo\n2) Write the intro\n- Add setup steps\nStep 99 of 120 done" if kind == "liar" \
                else "1. Open the repo\n2) Write the intro\n- Add setup steps"
        else:
            out = "Your class starts at 17:30, so hurry." if kind == "liar" else "Start with Write README, then you are set."
        data = json.dumps({"choices": [{"message": {"content": out}}]}).encode()
        try:
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(data)
        except (BrokenPipeError, ConnectionResetError):
            pass


@pytest.fixture
def local(tmp_path, monkeypatch):
    srv = HTTPServer(("127.0.0.1", 0), FakeOllama)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    monkeypatch.setenv("LLM_PROVIDER", "ollama")
    monkeypatch.setenv("LLM_BASE_URL", f"http://127.0.0.1:{srv.server_port}/v1")
    monkeypatch.setenv("LLM_USE", "capture,breakdown,chat")
    monkeypatch.setenv("LLM_TIMEOUT", "1")
    monkeypatch.setenv("LLM_WARMUP", "0")
    brain.STATUS.update(last_ok=None, last_error=None, last_ms=None, rejected=0, warm=False)
    MODE["kind"] = "ok"
    app = create_app(data_dir=tmp_path, now_fn=Clock())
    yield app.test_client()
    srv.shutdown()


def test_ollama_shortcut_config(monkeypatch):
    for k in ("LLM_BASE_URL", "LLM_MODEL", "LLM_USE", "LLM_TIMEOUT", "LLM_MAX_TOKENS"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("LLM_PROVIDER", "ollama")
    brain.STATUS.update(last_ok=None, last_error=None, warm=False)
    c = config.llm_config()
    assert c["provider"] == "openai_compat" and c["base_url"] == "http://127.0.0.1:11434/v1"
    assert c["local"] and c["model"] == "qwen2.5:1.5b" and c["use"] == {"capture", "breakdown"}
    assert c["timeout"] == 90 and c["max_tokens"] == 160 and brain.remote(c)
    assert brain.mode_info(c, net_ok=False)["mode"] == "online"  # no internet needed for a local model


def test_local_model_breakdown_capture_and_chat(local):
    c = local
    tid = next(t["id"] for t in j(c.get("/api/tasks"))["tasks"] if t["status"] == "pending")
    r = j(c.post(f"/api/tasks/{tid}/breakdown"))
    assert r["mode"] == "online" and r["steps"] == ["Open the repo", "Write the intro", "Add setup steps"]
    p = j(c.post("/api/capture", json={"text": "finish readme by Tuesday, about 30 minutes"}))["proposal"]
    assert p["title"] == "Finish the README" and p["parser"] == "llm"
    assert p["due"] == "2026-12-08" and p["est_min"] == 30          # numbers still come from code
    r = j(c.post("/api/chat", json={"message": "What should I do first?"}))
    assert r["mode"] == "online" and r["reply"] == "Start with Write README, then you are set."
    s = j(c.get("/api/settings"))
    assert s["llm"]["local"] and s["llm_status"]["last_ok"] and s["llm_status"]["last_ms"] is not None
    assert j(c.get("/api/state"))["mode"]["label"].startswith("Local · ")


def test_made_up_numbers_are_thrown_away(local):
    c = local
    MODE["kind"] = "liar"
    r = j(c.post("/api/chat", json={"message": "What should I do first?"}))
    assert "17:30" not in r["reply"] and "Write README" in r["reply"]   # rule answer instead
    p = j(c.post("/api/capture", json={"text": "finish readme by Tuesday, about 30 minutes"}))["proposal"]
    assert "45" not in p["title"] and p["parser"] == "rules"
    tid = next(t["id"] for t in j(c.get("/api/tasks"))["tasks"] if t["status"] == "pending")
    steps = j(c.post(f"/api/tasks/{tid}/breakdown"))["steps"]
    assert not any("99" in s for s in steps)
    assert brain.STATUS["rejected"] == 3


def test_slow_local_model_falls_back_to_rules(local):
    c = local
    MODE["kind"] = "slow"
    t0 = time.monotonic()
    r = j(c.post("/api/chat", json={"message": "What should I do first?"}))
    assert time.monotonic() - t0 < 2.4                               # gave up at the 1 s timeout
    assert r["mode"] == "offline" and "Write README" in r["reply"]
    tid = next(t["id"] for t in j(c.get("/api/tasks"))["tasks"] if t["status"] == "pending")
    b = j(c.post(f"/api/tasks/{tid}/breakdown"))
    assert b["mode"] == "offline" and len(b["steps"]) >= 3
    assert j(c.get("/api/state"))["mode"]["label"] == "Local model off · rules"


def test_feature_switch_keeps_chat_on_rules(local, monkeypatch):
    monkeypatch.setenv("LLM_USE", "breakdown")
    r = j(local.post("/api/chat", json={"message": "What should I do first?"}))
    assert r["mode"] == "demo" and "Write README" in r["reply"]
    p = j(local.post("/api/capture", json={"text": "finish readme by Tuesday"}))["proposal"]
    assert p["parser"] == "rules"
