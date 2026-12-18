"""All numbers and rules live here, in plain code. The LLM only phrases things.

- parse_capture: turn a sentence into {title, due, est_min} with rules
- estimate:      correct the user's estimate from their own history
- build_nudge:   decide whether (and what) to proactively remind
"""
import datetime as dt
import re
import statistics

ISO = "%Y-%m-%dT%H:%M:%S"
NUM = r"(\d+(?:\.\d+)?|[零一二两三四五六七八九十]+)"
CN = {"零": 0, "一": 1, "二": 2, "两": 2, "三": 3, "四": 4, "五": 5,
      "六": 6, "七": 7, "八": 8, "九": 9}
WD = {"一": 0, "二": 1, "三": 2, "四": 3, "五": 4, "六": 5, "日": 6, "天": 6}
WD_NAME = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
EN_WD = {"mon": 0, "monday": 0, "tue": 1, "tues": 1, "tuesday": 1, "wed": 2, "weds": 2, "wednesday": 2, "wensday": 2, "wedensday": 2,
         "thu": 3, "thur": 3, "thurs": 3, "thursday": 3, "fri": 4, "friday": 4, "sat": 5, "saturday": 5,
         "sun": 6, "sunday": 6}
EN_MONTH = {m: i + 1 for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"])}
EN_NUM = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
          "seven": 7, "eight": 8, "nine": 9, "ten": 10, "fifteen": 15, "twenty": 20, "thirty": 30,
          "forty": 40, "forty-five": 45, "fifty": 50, "ninety": 90}
WD_RE = r"(mon(?:day)?|tue(?:s|sday)?|wed(?:s|nesday)?|wensday|wedensday|thu(?:r|rs|rsday)?|fri(?:day)?|sat(?:urday)?|sun(?:day)?)"


# ---------------------------------------------------------------- numbers
def cn_to_int(s):
    s = s.strip()
    if s.isdigit():
        return int(s)
    if "十" in s:
        a, b = s.split("十", 1)
        tens = CN.get(a, 0) if a else 1
        ones = CN.get(b, 0) if b else 0
        return tens * 10 + ones
    if len(s) == 1 and s in CN:
        return CN[s]
    return None


def to_num(s):
    if s is None:
        return None
    try:
        return float(s)
    except ValueError:
        if s.lower() in EN_NUM:
            return float(EN_NUM[s.lower()])
        v = cn_to_int(s)
        return float(v) if v is not None else None


def round5(x):
    return max(5, int(round(x / 5.0)) * 5)


def fmt_dur(minutes):
    """90 -> '1 h 30 min'; 45 -> '45 min'."""
    m = int(round(minutes))
    if m < 60:
        return f"{m} min"
    h, r = divmod(m, 60)
    return f"{h} h" if r == 0 else f"{h} h {r} min"


def fmt_clock(d):
    return d.strftime("%H:%M")


def parse_iso(s):
    return dt.datetime.strptime(s, ISO)


# ---------------------------------------------------------------- capture
ENW = r"(\d+(?:\.\d+)?|[零一二两三四五六七八九十]+|an?|one|two|three|four|five|six|seven|eight|nine|ten|fifteen|twenty|thirty|forty-five|forty|fifty|ninety)"


def parse_duration(text):
    total, spans = 0.0, []
    m = re.search(r"\b(?:half\s+an?\s+hour|half\s+hour|30\s*-?\s*min(?:ute)?s?)\b", text, re.I)
    if m and "half" in m.group(0).lower():
        return 30, [m.span()]
    m = re.search(r"(\d+(?:\.\d+)?)\s*(?:-|–|~|to|到|至)\s*(\d+(?:\.\d+)?)\s*(小时|hours?|hrs?|h|分钟|分|mins?|minutes?)(?![a-z])", text, re.I)
    if m:  # a range: plan for the upper end
        hi = float(m.group(2))
        return int(round(hi * 60 if m.group(3).lower()[0] in "h小" else hi)), [m.span()]
    m = re.search(r"\b(an?|one|\d+)\s+(?:hours?\s+and\s+a\s+half|and\s+a\s+half\s+hours?)\b", text, re.I)
    if m:
        return int((to_num(m.group(1)) + 0.5) * 60), [m.span()]
    m = re.search(NUM + r"\s*个半\s*小时", text)
    if m and to_num(m.group(1)) is not None:
        total += (to_num(m.group(1)) + 0.5) * 60
        spans.append(m.span())
    else:
        m = re.search(r"半\s*(?:个)?\s*小时", text)
        if m:
            total += 30
            spans.append(m.span())
        else:
            m = re.search(r"(?<![A-Za-z])" + ENW + r"\s*(?:个)?\s*(?:小时|hours?|hrs?|h)(?![a-z])", text, re.I)
            if m and to_num(m.group(1)) is not None:
                total += to_num(m.group(1)) * 60
                spans.append(m.span())
    m = re.search(r"(?<![A-Za-z])" + ENW + r"\s*(?:分钟|分|mins?|minutes?|m)(?![a-z])", text, re.I)
    if m and to_num(m.group(1)) is not None:
        if not any(a <= m.start() < b for a, b in spans):
            total += to_num(m.group(1))
            spans.append(m.span())
    return (int(round(total)) if spans and total > 0 else None), spans


def parse_due_en(text, today):
    t = text.lower()
    m = re.search(r"\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?\s+(\d{1,2})(?:st|nd|rd|th)?\b", t)
    if not m:
        m2 = re.search(r"\b(\d{1,2})(?:st|nd|rd|th)?\s+(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\b", t)
        if m2:
            m, mon, day = m2, EN_MONTH[m2.group(2)], int(m2.group(1))
        else:
            mon = day = None
    else:
        mon, day = EN_MONTH[m.group(1)], int(m.group(2))
    if not m:
        m = re.search(r"\b(\d{1,2})/(\d{1,2})\b", t)
        if m:
            mon, day = int(m.group(1)), int(m.group(2))
    if m and mon:
        try:
            d = dt.date(today.year, mon, day)
            if d < today:
                d = d.replace(year=today.year + 1)
            return d, m.span()
        except ValueError:
            pass
    m = re.search(r"\bnext\s+" + WD_RE + r"\b", t)
    if m:
        monday_next = today + dt.timedelta(days=7 - today.weekday())
        return monday_next + dt.timedelta(days=EN_WD[m.group(1)]), m.span()
    m = re.search(r"\b(?:this\s+|on\s+)?" + WD_RE + r"\b", t)
    if m:
        delta = (EN_WD[m.group(1)] - today.weekday()) % 7
        return today + dt.timedelta(days=delta), m.span()
    m = re.search(r"\b(?:the\s+)?day\s+after\s+tomorrow\b", t)
    if m:
        return today + dt.timedelta(days=2), m.span()
    m = re.search(r"\b(tomorrow|tmrw|tmr|today|tonight|this\s+(?:morning|afternoon|evening))\b", t)
    if m:
        return today + dt.timedelta(days=1 if m.group(1).startswith("tm") or m.group(1) == "tomorrow" else 0), m.span()
    return None, None


def _month_end(d):
    nxt = (d.replace(day=28) + dt.timedelta(days=4)).replace(day=1)
    return nxt - dt.timedelta(days=1)


def _next_month_first(d):
    return (d.replace(day=28) + dt.timedelta(days=4)).replace(day=1)


def _day_of_month(day, today):
    """'the 15th' / '15号': this month if still ahead, otherwise next month."""
    for base in (today.replace(day=1), _next_month_first(today)):
        try:
            d = base.replace(day=day)
        except ValueError:
            continue
        if d >= today:
            return d
    return None


def parse_due_relative(text, today):
    """Relative phrasings: in 3 days, next week, this weekend, end of month, the 15th, 2026-12-15 (and Chinese ones)."""
    t = text.lower()
    m = re.search(r"\b(20\d\d)-(\d{1,2})-(\d{1,2})\b", t) or re.search(r"\b(\d{1,2})/(\d{1,2})/(20\d\d)\b", t)
    if m:
        g = m.groups()
        y, mo, d = (int(g[0]), int(g[1]), int(g[2])) if len(g[0]) == 4 else (int(g[2]), int(g[0]), int(g[1]))
        try:
            return dt.date(y, mo, d), m.span()
        except ValueError:
            pass
    m = re.search(r"\bin\s+(\d+|an?|one|two|three|four|five|six|seven|ten|a\s+couple\s+of)\s+(days?|weeks?)\b", t)
    if m:
        n = 2 if "couple" in m.group(1) else int(to_num(m.group(1)))
        return today + dt.timedelta(days=n * (7 if m.group(2).startswith("week") else 1)), m.span()
    m = re.search(r"\b(?:by\s+|at\s+)?(?:the\s+)?end\s+of\s+(?:the\s+|this\s+)?(week|month)\b|\b(eow|eom)\b", t)
    if m:
        kind = m.group(1) or ("week" if m.group(2) == "eow" else "month")
        if kind == "week":
            return today + dt.timedelta(days=max(0, 4 - today.weekday())), m.span()
        return _month_end(today), m.span()
    m = re.search(r"\bnext\s+weekend\b", t)
    if m:
        return today + dt.timedelta(days=(5 - today.weekday()) % 7 + 7), m.span()
    m = re.search(r"\b(?:this\s+|the\s+)?weekend\b", t)
    if m:
        return today + dt.timedelta(days=0 if today.weekday() >= 5 else 5 - today.weekday()), m.span()
    m = re.search(r"\bnext\s+week\b", t)
    if m:
        return today + dt.timedelta(days=7 - today.weekday()), m.span()
    m = re.search(r"\bnext\s+month\b", t)
    if m:
        return _next_month_first(today), m.span()
    m = re.search(r"\b(?:on|by|due|before|until)\s+(?:the\s+)?(\d{1,2})(?:st|nd|rd|th)\b|\b(?:on\s+|by\s+)?the\s+(\d{1,2})(?:st|nd|rd|th)?\b(?!\s*(?:min|hour|h\b|time|birthday|anniversary))", t)
    if m:
        d = _day_of_month(int(m.group(1) or m.group(2)), today)
        if d:
            return d, m.span()
    m = re.search(r"\b(tom+or+ow|tmw|2moro|tomorow)\b", t)
    if m:
        return today + dt.timedelta(days=1), m.span()
    m = re.search(r"\btonite\b", t)
    if m:
        return today, m.span()
    # Chinese
    m = re.search(r"([0-9]+|[零一二两三四五六七八九十]+)\s*(天|周|个?星期)\s*(?:后|以后|之后|内|之内|以内)", text)
    if m:
        n = int(to_num(m.group(1)))
        return today + dt.timedelta(days=n * (1 if m.group(2) == "天" else 7)), m.span()
    m = re.search(r"下\s*(?:个)?\s*周末", text)
    if m:
        return today + dt.timedelta(days=(5 - today.weekday()) % 7 + 7), m.span()
    m = re.search(r"(?:这\s*(?:个)?\s*)?周末", text)
    if m:
        return today + dt.timedelta(days=0 if today.weekday() >= 5 else 5 - today.weekday()), m.span()
    m = re.search(r"月底|月末", text)
    if m:
        return _month_end(today), m.span()
    m = re.search(r"下\s*(?:个)?\s*月", text)
    if m:
        return _next_month_first(today), m.span()
    m = re.search(r"下\s*(?:个)?\s*(?:周|星期|礼拜)(?![一二三四五六日天])", text)
    if m:
        return today + dt.timedelta(days=7 - today.weekday()), m.span()
    m = re.search(r"(?<![月\d])(\d{1,2})\s*[号日]", text)
    if m:
        d = _day_of_month(int(m.group(1)), today)
        if d:
            return d, m.span()
    return None, None


def parse_due(text, today):
    """Returns (date | None, span | None). Weekday words mean the next such day."""
    m = re.search(r"(\d{1,2})\s*月\s*(\d{1,2})\s*[日号]?", text)
    if m:
        try:
            d = dt.date(today.year, int(m.group(1)), int(m.group(2)))
            if d < today:
                d = d.replace(year=today.year + 1)
            return d, m.span()
        except ValueError:
            pass
    d, sp = parse_due_relative(text, today)  # before weekdays: "next weekend" must not read as a weekday
    if d:
        return d, sp
    d, sp = parse_due_en(text, today)
    if d:
        return d, sp
    m = re.search(r"(\d{1,2})\s*月\s*(\d{1,2})\s*[日号]?", text)
    if m:
        try:
            d = dt.date(today.year, int(m.group(1)), int(m.group(2)))
            if d < today:
                d = d.replace(year=today.year + 1)
            return d, m.span()
        except ValueError:
            pass
    m = re.search(r"下\s*(?:个)?\s*(?:周|星期|礼拜)\s*([一二三四五六日天])", text)
    if m:
        monday_next = today + dt.timedelta(days=7 - today.weekday())
        return monday_next + dt.timedelta(days=WD[m.group(1)]), m.span()
    m = re.search(r"(?:这\s*(?:个)?\s*)?(?:周|星期|礼拜)\s*([一二三四五六日天])", text)
    if m:
        delta = (WD[m.group(1)] - today.weekday()) % 7
        return today + dt.timedelta(days=delta), m.span()
    m = re.search(r"大后天|后天|明天|明早|明晚|今天|今晚|今日|当天", text)
    if m:
        off = {"大后天": 3, "后天": 2, "明天": 1, "明早": 1, "明晚": 1}.get(m.group(0), 0)
        return today + dt.timedelta(days=off), m.span()
    return None, None


def _cut(text, spans):
    for a, b in sorted(spans, reverse=True):
        text = text[:a] + " " + text[b:]
    return text


def parse_capture(text, today=None):
    today = today or dt.date.today()
    raw = text.strip()
    est, dur_spans = parse_duration(raw)
    due, due_span = parse_due(raw, today)
    spans = list(dur_spans)
    if due_span:
        a, b = due_span
        tail = re.match(r"\s*(?:之前|以前|前|截止|交)", raw[b:])
        head = re.search(r"(?:\b(?:by|due|before|on|until)\s+)$", raw[:a], re.I)
        spans.append((head.start() if head else a, b + (tail.end() if tail else 0)))
    t = _cut(raw, spans)
    t = re.sub(r"\b(?:about|around|roughly|approx\.?|takes?|for|will\s+take|should\s+take|maybe)\s*(?=[,.;]|$|\s*$)", " ", t, flags=re.I)
    t = re.sub(r"(?:,|\s)\s*(?:about|around|roughly|takes?|for|maybe)\s*$", " ", t, flags=re.I)
    t = re.sub(r"^\s*(?:please\s+)?(?:remind\s+me\s+to|i\s+(?:need|have|want)\s+to|i\s+should|i\s+must|i\s+gotta|need\s+to|have\s+to|gotta|todo:?|to\s+do:?)\s+", "", t, flags=re.I)
    t = re.sub(r"\b(finish|write|do|read|fix|make)\s+up\b", r"\1", t, flags=re.I)
    t = re.sub(r"(大概|大约|大致|差不多|估计|预计|约|需要|要花|花)\s*(?=[，,。 ]|$)", " ", t)
    t = re.sub(r"^\s*(?:请|麻烦)?\s*(?:帮我|提醒我|记得|记一下|记下|我要|我得|我需要|我想要|我想)\s*", "", t)
    t = re.sub(r"(写|做|看|改|刷|测|整理|读)完", r"\1", t)
    t = re.sub(r"[，,。.;；:：、]+", " ", t)
    t = re.sub(r"\s+(?:左右|吧|啦|哦)\s*$", "", t)
    title = " ".join(t.split()).strip(" -")
    if title and title[0].islower() and title.isascii():
        title = title[0].upper() + title[1:]
    return {"title": title or raw[:40], "due": due.isoformat() if due else None,
            "est_min": est, "parser": "rules"}


# --------------------------------------------------------------- estimates
def estimate(est_user_min, history):
    """Correct a user's estimate with their own past ratios (actual / estimate).

    Prefers real history when there are >= 3 real records, otherwise uses sample
    records (and says so). Needs >= 3 records of either kind to correct anything.
    """
    out = {"enough": False, "n": 0, "basis": None, "multiplier": None,
           "adjusted_min": est_user_min, "learning_need": 3}
    real = [h for h in history if h.get("source") != "sample"]
    sample = [h for h in history if h.get("source") == "sample"]
    pool, basis = (real, "real") if len(real) >= 3 else ((sample, "sample") if len(sample) >= 3 else (real, None))
    out["n"] = len(pool)
    out["real_n"] = len(real)
    if not est_user_min or basis is None:
        return out
    ratios = [h["actual_min"] / h["est_user_min"] for h in pool if h["est_user_min"] > 0]
    mult = min(3.0, max(0.5, statistics.median(ratios)))
    adj = round5(est_user_min * mult)
    if abs(adj - est_user_min) <= 2:
        adj = est_user_min
    out.update(enough=True, basis=basis, multiplier=round(mult, 2), adjusted_min=adj)
    return out


def elapsed_sec(task, now):
    base = task.get("timer_accum_sec") or 0
    s = task.get("timer_started_at")
    if s:
        base += max(0, (now - parse_iso(s)).total_seconds())
    return int(base)


def due_label(due, today):
    if not due:
        return None
    d = dt.date.fromisoformat(due)
    delta = (d - today).days
    if delta < 0:
        return f"Overdue {-delta} day" + ("s" if delta < -1 else "")
    if delta == 0:
        return "Today"
    if delta == 1:
        return "Tomorrow"
    if delta < 7:
        return WD_NAME[d.weekday()]
    return d.strftime("%b ") + str(d.day)


# -------------------------------------------------------------------- nudge
def next_event(events, now):
    for e in events:
        end = e.get("end") or e["start"]
        if end > now:
            return e
    return None


def build_nudge(tasks, events, now, history, snooze_until=None, muted=()):
    """Decide whether to remind. Pure rules; returns None when quiet is better."""
    if now.hour >= 23 or now.hour < 7:
        return None
    if snooze_until and now < snooze_until:
        return None
    pending = [t for t in tasks if t["status"] == "pending"]
    if not pending or any(t.get("timer_started_at") for t in pending):
        return None
    today = now.date()

    def key(t):
        return (t["due"] is None, t["due"] or "9999", t["id"])
    top = sorted(pending, key=key)[0]
    est_info = estimate(top.get("est_user_min"), history)
    est = est_info["adjusted_min"]
    ev = next_event([e for e in events if e["start"] - now <= dt.timedelta(hours=10)], now)
    title = top["title"]
    nd = {"task_id": top["id"], "task_title": title, "est_min": est,
          "estimate": est_info, "event": None, "minutes_to_event": None}

    if ev and ev["start"] > now:
        m = int((ev["start"] - now).total_seconds() // 60)
        nd.update(event={"title": ev["title"], "start": ev["start"].strftime(ISO)}, minutes_to_event=m)
        head = f"\"{ev['title']}\" at {fmt_clock(ev['start'])}, in {fmt_dur(m)}. "
        if est:
            slack = m - est
            if slack >= 15:
                kind, text = "start_in_time", f"{head}\"{title}\" takes about {fmt_dur(est)}. Start now and you'll still have {fmt_dur(slack)} left."
            elif slack >= 0:
                kind, text = "tight", f"{head}\"{title}\" takes about {fmt_dur(est)}. It's tight, start right away."
            else:
                kind, text = "not_enough", f"{head}\"{title}\" takes about {fmt_dur(est)}, not enough time. Break it down or move it later."
            nd["reason"] = (f"Because \"{ev['title']}\" starts in {fmt_dur(m)}, and \"{title}\" "
                            f"takes about {fmt_dur(est)} {'based on your history' if est_info['enough'] else 'by your estimate'}.")
        else:
            kind, text = "no_estimate", f"{head}\"{title}\" has no estimate yet. Roughly how long will it take?"
            nd["reason"] = f"Because \"{ev['title']}\" is coming up and \"{title}\" has no estimate."
    else:
        lbl = due_label(top.get("due"), today)
        if lbl and lbl.startswith("Overdue"):
            kind = "overdue"
            text = f"\"{title}\" is {lbl.lower()}. About {fmt_dur(est)}, start now?" if est else f"\"{title}\" is {lbl.lower()}."
            nd["reason"] = f"Because \"{title}\" is past its due date."
        elif lbl == "Today":
            kind = "due_today"
            text = f"\"{title}\" is due today. About {fmt_dur(est)}, start now?" if est else f"\"{title}\" is due today."
            nd["reason"] = f"Because \"{title}\" is due today."
        else:
            kind = "next_task"
            text = f"Next up: \"{title}\", about {fmt_dur(est)}." if est else f"Next up: \"{title}\"."
            nd["reason"] = "Because it's the first thing on your list."
    if kind in set(muted):
        return None
    nd.update(kind=kind, text=text)
    return nd
