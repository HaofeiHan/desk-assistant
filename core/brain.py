"""Language layer. Code decides *what* is true (sources, numbers, actions);
the LLM, when configured, only phrases the answer. Without an LLM (or when
offline) a rule-based mock phrases it from the same facts, and says so.
"""
import json
import re
import time
import urllib.request

from . import logic

# last_ms: how long the last model call took; rejected: replies thrown away by the number check
STATUS = {"last_ok": None, "last_error": None, "last_ms": None, "rejected": 0, "warm": False}

SYSTEM = (
    "You are a personal assistant that lives on the user's desk. Reply in English, 1 to 3 short, "
    "friendly sentences, no markdown. Use only the events, tasks and numbers given in FACTS; never "
    "calculate or invent times or events yourself. If FACTS do not answer the question, say so and "
    "suggest what the user could add."
)


# ------------------------------------------------------------------ LLM IO
def _post_json(url, headers, payload, timeout=20):
    req = urllib.request.Request(
        url, data=json.dumps(payload).encode("utf-8"),
        headers={**headers, "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def llm_text(system, user, cfg, max_tokens=400):
    """One model call. Timeout and length come from the config (small local models need
    a long timeout and short answers). Records success/failure and latency in STATUS."""
    p, t0 = cfg["provider"], time.monotonic()
    max_tokens = min(max_tokens, cfg.get("max_tokens", max_tokens))
    timeout = cfg.get("timeout", 20)
    try:
        if p == "anthropic":
            data = _post_json(
                "https://api.anthropic.com/v1/messages",
                {"x-api-key": cfg["api_key"], "anthropic-version": "2023-06-01"},
                {"model": cfg["model"], "max_tokens": max_tokens, "system": system,
                 "messages": [{"role": "user", "content": user}]}, timeout)
            out = "".join(b.get("text", "") for b in data.get("content", []) if b.get("type") == "text")
        elif p == "openai_compat":
            base = (cfg["base_url"] or "https://api.openai.com/v1").rstrip("/")
            headers = {"Authorization": "Bearer " + cfg["api_key"]} if cfg.get("api_key") else {}
            data = _post_json(
                base + "/chat/completions", headers,
                {"model": cfg["model"], "max_tokens": max_tokens, "temperature": 0.3,
                 "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}, timeout)
            out = data["choices"][0]["message"]["content"]
        else:
            raise RuntimeError("no remote provider")
    except Exception as e:
        STATUS.update(last_ok=False, last_error=str(e)[:120], last_ms=int((time.monotonic() - t0) * 1000))
        raise
    STATUS.update(last_ok=True, last_error=None, last_ms=int((time.monotonic() - t0) * 1000), warm=True)
    return out


def remote(cfg):
    return cfg["provider"] != "mock" and bool(cfg.get("api_key") or cfg["provider"] == "openai_compat")


def uses(cfg, feature):
    """Is the model switched on for this feature (LLM_USE)? Everything else stays on instant rules."""
    return remote(cfg) and feature in cfg.get("use", {"capture", "breakdown", "chat"})


def mode_info(cfg, net_ok):
    if not remote(cfg):
        return {"mode": "demo", "label": "Offline rules", "local": False}
    if cfg.get("local"):  # a model on this Pi needs no internet, only a running server
        name = cfg["model"]
        if STATUS["last_ok"] is False:
            return {"mode": "offline", "label": "Local model off · rules", "local": True}
        return {"mode": "online", "label": f"Local · {name}" if STATUS["warm"] else f"Local · {name} (loading)", "local": True}
    if not net_ok or STATUS["last_ok"] is False:
        return {"mode": "offline", "label": "Offline · rules", "local": False}
    name = "Claude" if cfg["provider"] == "anthropic" else cfg["model"]
    return {"mode": "online", "label": f"Online · {name}", "local": False}


def warmup(cfg):
    """Load the model into memory once at start-up so the first real request isn't the slow one."""
    if not remote(cfg) or not cfg.get("local"):
        return
    for _ in range(12):  # Ollama may still be starting after a reboot: retry for ~2 minutes
        try:
            llm_text("Reply with OK.", "OK", cfg, 2)
            return
        except Exception:  # noqa: BLE001
            time.sleep(10)


# ------------------------------------------------------------- number guard
NUM_RE = re.compile(r"\d+(?:[.:]\d+)?")


def _nums(text):
    out = set()
    for m in NUM_RE.findall(text or ""):
        out.add(m)
        out.update(re.split(r"[.:]", m))
    return {n.lstrip("0") or "0" for n in out}


def numbers_ok(reply_text, *allowed_sources):
    """The model may only repeat numbers it was given (facts, the rule answer, the user's words).
    Any other number means it made something up, so the reply is thrown away."""
    allowed = set()
    for src in allowed_sources:
        allowed |= _nums(src if isinstance(src, str) else json.dumps(src, ensure_ascii=False, default=str))
    return _nums(reply_text) <= allowed


def _json_in(text):
    m = re.search(r"\{.*\}|\[.*\]", text, re.S)
    return json.loads(m.group(0)) if m else None


# ------------------------------------------------------------------ capture
def parse_capture(text, today, cfg):
    """Rules read the due date and the duration (code decides numbers). If the model is on for
    capture, it only rewrites the title into a short, clean task name."""
    base = logic.parse_capture(text, today)
    if not uses(cfg, "capture"):
        return base, "demo"
    try:
        out = llm_text(
            "Rewrite the user's sentence as a short to-do title (2 to 6 words, English, no dates, "
            "no times, no durations). Output the title only.", text, cfg, 24)
        title = re.sub(r"^[\s\"'*-]+|[\s\"'.*]+$", "", out.strip().splitlines()[0] if out.strip() else "")
        if title and len(title) <= 60 and numbers_ok(title, text):
            return {**base, "title": title, "parser": "llm"}, "online"
        STATUS["rejected"] += 1
        return base, "online"
    except Exception:  # noqa: BLE001
        return base, "offline"


# ------------------------------------------------------------- breakdown
STEP_RULES = [  # (keywords, steps) — first match wins; offline only
    (("readme", "documentation", "docs"), ["Say what the project does", "Write setup and run steps", "Add screenshots and notes"]),
    (("slide", "ppt", "deck", "presentation", "demo", "展示"), ["Outline the story", "Build the key slides", "Add visuals and rehearse once"]),
    (("essay", "paper", "report", "write-up", "writeup", "论文", "报告"), ["Collect sources and notes", "Write a rough outline", "Draft the body", "Edit and format"]),
    (("study", "review", "exam", "quiz", "test prep", "复习", "考试"), ["List the topics", "Go through notes topic by topic", "Do practice questions", "Review the mistakes"]),
    (("read",), ["Skim headings and figures", "Read the key sections", "Write a 3-line summary"]),
    (("bug", "fix", "debug", "code", "coding", "program", "implement"), ["Reproduce the problem", "Find the cause", "Make the change", "Test it"]),
    (("email", "reply", "message"), ["Decide what you need from them", "Write a short draft", "Proofread and send"]),
    (("flash", "install", "set up", "setup", "pi os", "系统", "刷"), ["Get the SD card and software ready", "Write the image and boot", "Connect to Wi-Fi and log in"]),
    (("clean", "tidy", "laundry", "organize", "整理"), ["Clear the surfaces", "Sort what is left", "Put things away"]),
    (("shop", "buy", "groceries", "买"), ["Write the list", "Check what you already have", "Go and buy"]),
    (("meeting", "call", "interview", "会"), ["Write down your goals", "Prepare your questions", "Note the outcome afterwards"]),
]


def mock_steps(title):
    t = title.lower()
    for keys, steps in STEP_RULES:
        if any(k in t for k in keys):
            return steps
    return ["Decide what \"done\" looks like", "Make a first version", "Check it and wrap up"]


def breakdown(title, cfg):
    if not uses(cfg, "breakdown"):
        return mock_steps(title), "demo"
    try:
        out = llm_text("Break the task into 3 to 5 short steps (under 8 words each) that can be started "
                       "right away. One step per line. No numbers, no extra text.", title, cfg, 120)
        steps = []
        for line in out.splitlines():
            line = re.sub(r"^\s*(?:[-*•]|\d+[.)])\s*", "", line).strip().strip('"')
            if 2 <= len(line) <= 60 and not line.endswith(":"):
                steps.append(line)
        try:  # some models still answer with a JSON array
            arr = _json_in(out)
            if isinstance(arr, list) and len(arr) >= 2:
                steps = [str(x).strip()[:60] for x in arr if str(x).strip()]
        except ValueError:
            pass
        if 2 <= len(steps) <= 6 and numbers_ok(" ".join(steps), title):
            return steps[:5], "online"
        STATUS["rejected"] += 1
        return mock_steps(title), "online"
    except Exception:  # noqa: BLE001
        return mock_steps(title), "offline"


# ------------------------------------------------------------------ intents
REMEMBER_RE = r"^\s*(?:please\s+)?(?:remember(?:\s+that)?|note(?:\s+that)?|请?记住|记一下|帮我记)\s*[:：，,]?\s*"


def detect_intent(msg):
    m = msg.strip()
    low = m.lower()
    if re.match(REMEMBER_RE, m, re.I):
        return "remember"
    if re.search(r"break\s*(?:it|this|that)?\s*down|breakdown|split|steps for|拆解|拆分|分解|分成|拆开", low):
        return "breakdown"
    if re.search(r"know about me|remember about me|about me|my profile|了解我|知道我|记得我|关于我", low):
        return "memory"
    if re.search(r"what should i|what do i do|do first|priorit|plan my|focus on|start with|what's next|whats next|先做|该做|做什么|优先|计划", low):
        return "plan"
    if re.search(r"schedule|calendar|event|class|meeting|what time|when is|agenda|日程|几点|有课|会议|安排|日历|课表", low):
        return "schedule"
    if re.search(r"how long|estimate|minutes|take me|估|多久|多长|多少分钟|要花", low):
        return "estimate"
    if re.search(r"temp|device|cpu|memory usage|power|raspberry|\bpi\b|温度|设备|内存|供电|树莓派", low):
        return "device"
    if re.search(r"today|tonight|afternoon|morning|evening|下午|上午|晚上|今天", low):
        return "plan"
    if re.search(r"task|to-?do|list|事项|任务|待办", low):
        return "tasks"
    return "chat"


# ------------------------------------------------------------------- facts
def q(s):
    return f"\"{s}\""


def _pending(ctx):
    ps = [t for t in ctx["tasks"] if t["status"] == "pending"]
    return sorted(ps, key=lambda t: (t["due"] is None, t["due"] or "9999", t["id"]))


def _day_word(d, now):
    delta = (d.date() - now.date()).days
    return "today" if delta == 0 else "tomorrow" if delta == 1 else d.strftime("%a")


def _event_src(e, now):
    m = int((e["start"] - now).total_seconds() // 60)
    when = f"in {logic.fmt_dur(m)}" if m > 0 else "happening now"
    return {"kind": "schedule", "icon": "calendar", "label": "Schedule", "page": "schedule",
            "detail": f"{logic.fmt_clock(e['start'])} {e['title']}, {when}"}


def _task_src(t):
    est = t.get("est") or {}
    if t.get("est_user_min") and est.get("enough"):
        d = f"{t['title']}: you said {t['est_user_min']} min, about {est['adjusted_min']} min (computed)"
    elif t.get("est_user_min"):
        d = f"{t['title']}: you said {t['est_user_min']} min (not enough history to adjust)"
    else:
        d = f"{t['title']} (no estimate)"
    return {"kind": "tasks", "icon": "checklist", "label": "Tasks", "page": "tasks", "detail": d}


def _mem_src(line):
    return {"kind": "memory", "icon": "notebook", "label": "About you", "page": "memory",
            "detail": f"You said: {line}"}


def _relevant_mem(ctx, words=("first", "best", "morning", "afternoon", "evening", "focus", "energy",
                              "habit", "prefer", "like", "先", "最", "下午", "上午", "晚上", "效率", "专注", "习惯", "喜欢")):
    return [l for l in ctx["profile"] if any(w in l.lower() for w in words)][:2]


def _find_task(msg, ctx):
    ps = _pending(ctx)
    for t in ps:
        if t["title"] and t["title"].lower() in msg.lower():
            return t
    return ps[0] if ps else None


def compose(intent, msg, ctx):
    """-> (facts, sources, actions, mock_text)"""
    now, events, ps = ctx["now"], ctx["events"], _pending(ctx)
    ev = logic.next_event(events, now)
    sources, actions, facts = [], [], {"intent": intent}
    open_tasks = {"type": "open", "page": "tasks", "label": "Open Tasks"}

    if intent == "plan":
        if not ps:
            return facts, sources, [open_tasks], "Nothing on your list. Tell me one thing you need to do and I'll add it."
        top = ps[0]
        est = (top.get("est") or {}).get("adjusted_min") or top.get("est_user_min")
        sources.append(_task_src(top))
        txt = f"Start with {q(top['title'])}" + (f", about {logic.fmt_dur(est)}. " if est else ". ")
        facts["first_task"] = {"title": top["title"], "estimate_min": est}
        if ev:
            m = int((ev["start"] - now).total_seconds() // 60)
            sources.insert(0, _event_src(ev, now))
            facts["next_event"] = {"title": ev["title"], "start": logic.fmt_clock(ev["start"]), "minutes_away": m}
            if m > 0 and est:
                slack = m - est
                facts["minutes_left_after"] = slack
                txt += (f"{q(ev['title'])} at {logic.fmt_clock(ev['start'])} is {logic.fmt_dur(m)} away, so you'll have {logic.fmt_dur(slack)} to spare. "
                        if slack >= 0 else
                        f"{q(ev['title'])} at {logic.fmt_clock(ev['start'])} is only {logic.fmt_dur(m)} away, not enough to finish. Do the first part now. ")
            elif m > 0:
                txt += f"{q(ev['title'])} at {logic.fmt_clock(ev['start'])} is {logic.fmt_dur(m)} away. "
        if len(ps) > 1:
            txt += f"After that: {q(ps[1]['title'])}. "
        mem = _relevant_mem(ctx)
        for l in mem:
            sources.append(_mem_src(l))
        if mem:
            facts["you_said"] = mem
            txt += f"You told me: {mem[0]}."
        actions.append(open_tasks)
        if ev:
            actions.append({"type": "open", "page": "schedule", "label": "Open Schedule"})
        return facts, sources, actions, txt.strip()

    if intent == "schedule":
        up = [e for e in events if e["end"] > now][:4]
        if not up:
            return facts, sources, [{"type": "open", "page": "schedule", "label": "Open Schedule"}], \
                "Nothing on your calendar soon. You can add an event on the Schedule page."
        sources.append(_event_src(up[0], now))
        items = [f"{_day_word(e['start'], now)} {logic.fmt_clock(e['start'])} {e['title']}" for e in up]
        facts["upcoming"] = items
        return facts, sources, [{"type": "open", "page": "schedule", "label": "Open Schedule"}], \
            "Coming up: " + "; ".join(items) + "."

    if intent == "tasks":
        if not ps:
            return facts, sources, [open_tasks], "You have no open tasks."
        sources.append(_task_src(ps[0]))
        names = ", ".join(q(t["title"]) for t in ps[:4])
        facts["open_tasks"] = [t["title"] for t in ps]
        txt = f"You have {len(ps)} open task{'s' if len(ps) > 1 else ''}: {names}" + (" and more." if len(ps) > 4 else ".")
        return facts, sources, [open_tasks], txt

    if intent == "estimate":
        dur, _ = logic.parse_duration(msg)
        t = _find_task(msg, ctx)
        user_est = dur or (t.get("est_user_min") if t else None)
        if not user_est:
            return facts, sources, [], "Tell me your guess, like \"README, I think 30 minutes\", and I'll adjust it with your history."
        est = logic.estimate(user_est, ctx["history"])
        facts["estimate"] = {"you_said": user_est, "adjusted": est["adjusted_min"], "records": est["n"], "multiplier": est["multiplier"]}
        if t:
            sources.append(_task_src(t))
        if est["enough"]:
            pct = round((est["multiplier"] - 1) * 100)
            lab = "sample records" if est["basis"] == "sample" else "your own records"
            word = f"you usually take {pct}% longer" if pct > 0 else (f"you usually take {-pct}% less" if pct < 0 else "you're usually spot on")
            txt = f"You said {logic.fmt_dur(user_est)}. Based on {est['n']} {lab} ({word}), plan for about {logic.fmt_dur(est['adjusted_min'])}."
        else:
            txt = f"You said {logic.fmt_dur(user_est)}. I need 3 finished tasks with times to adjust it (I have {est['n']}), so I'll keep your number."
        return facts, sources, [open_tasks], txt

    if intent == "memory":
        ls = ctx["profile"]
        facts["about_you"] = ls
        act = [{"type": "open", "page": "memory", "label": "Open About You"}]
        if not ls:
            return facts, sources, act, "I don't know anything about you yet. Say \"Remember: ...\" and I'll ask before saving it."
        sources += [_mem_src(l) for l in ls[:3]]
        return facts, sources, act, f"I have {len(ls)} note{'s' if len(ls) > 1 else ''}: " + "; ".join(ls[:4]) + ("..." if len(ls) > 4 else ".")

    if intent == "remember":
        body = re.sub(REMEMBER_RE, "", msg.strip(), flags=re.I).strip()
        if not body:
            return facts, sources, [], "What should I remember? For example: \"Remember: I focus best in the morning.\""
        facts["to_save"] = body
        return facts, sources, [{"type": "remember", "text": body, "label": "Save this"}], \
            f"Save {q(body)} to About You?"

    if intent == "breakdown":
        t = _find_task(msg, ctx)
        if not t:
            return facts, sources, [], "There's nothing to break down yet. Add a task first."
        sources.append(_task_src(t))
        return facts, sources, [{"type": "breakdown", "task_id": t["id"], "label": "Break down"}], \
            f"Let's break down {q(t['title'])}."

    if intent == "device":
        d = ctx.get("device") or {}
        facts["device"] = {k: d.get(k) for k in ("temp_c", "cpu_pct", "online")}
        parts = []
        if d.get("temp_c") is not None:
            parts.append(f"{d['temp_c']}°C")
        if d.get("cpu_pct") is not None:
            parts.append(f"CPU {d['cpu_pct']}%")
        if d.get("mem_avail"):
            parts.append(f"{d['mem_avail'] // 1048576} MB memory free")
        parts.append("network OK" if d.get("online") else "no network")
        sources.append({"kind": "device", "icon": "cpu", "label": "Device", "page": "device", "detail": ", ".join(parts)})
        return facts, sources, [{"type": "open", "page": "device", "label": "Open Device"}], "Right now: " + ", ".join(parts) + "."

    return facts, sources, [], "I can check your schedule, plan your tasks and estimate how long things take. Try \"What should I do first?\""


def reply(message, ctx, cfg, net_ok=True):
    intent = detect_intent(message)
    facts, sources, actions, mock_text = compose(intent, message, ctx)
    text, mode = mock_text, ("online" if uses(cfg, "chat") else "demo")
    if uses(cfg, "chat") and intent not in ("remember", "breakdown"):
        try:
            user = json.dumps({"now": ctx["now"].strftime("%Y-%m-%d %H:%M"), "user_said": message,
                               "FACTS": facts, "reference_answer": mock_text}, ensure_ascii=False, default=str)
            out = llm_text(SYSTEM, user, cfg).strip()
            if out and numbers_ok(out, facts, mock_text, message, ctx["now"].strftime("%Y-%m-%d %H:%M")):
                text = out
            elif out:
                STATUS["rejected"] += 1
        except Exception:  # noqa: BLE001
            text, mode = mock_text, "offline"
    return {"intent": intent, "reply": text, "sources": sources, "actions": actions, "mode": mode}
