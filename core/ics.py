"""Minimal read-only ICS reader (stdlib only).

Supports: UTC / TZID / floating / all-day DTSTART, line folding, escaped text,
and simple recurring events (FREQ=DAILY|WEEKLY with INTERVAL / BYDAY / COUNT / UNTIL).
Not supported: MONTHLY / YEARLY recurrence, EXDATE, per-instance overrides.
"""
import datetime as dt
import re
import time
import urllib.request
from zoneinfo import ZoneInfo

_CACHE = {"url": None, "ts": 0, "text": None}
DAYS = {"MO": 0, "TU": 1, "WE": 2, "TH": 3, "FR": 4, "SA": 5, "SU": 6}


def _unfold(text):
    out = []
    for line in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        if line[:1] in (" ", "\t") and out:
            out[-1] += line[1:]
        else:
            out.append(line)
    return out


def _unescape(s):
    return (s.replace("\\n", " ").replace("\\N", " ").replace("\\,", ",")
            .replace("\\;", ";").replace("\\\\", "\\"))


def _local_tz():
    return dt.datetime.now().astimezone().tzinfo


def _parse_dt(value, params):
    """Return (naive local datetime, all_day)."""
    value = value.strip()
    if len(value) == 8 and value.isdigit():
        return dt.datetime.strptime(value, "%Y%m%d"), True
    if value.endswith("Z"):
        d = dt.datetime.strptime(value, "%Y%m%dT%H%M%SZ").replace(tzinfo=dt.timezone.utc)
        return d.astimezone(_local_tz()).replace(tzinfo=None), False
    d = dt.datetime.strptime(value[:15], "%Y%m%dT%H%M%S")
    m = re.search(r"TZID=([^;:]+)", params)
    if m:
        try:
            d = d.replace(tzinfo=ZoneInfo(m.group(1))).astimezone(_local_tz()).replace(tzinfo=None)
        except Exception:
            pass
    return d, False


def _expand(ev, rrule, win_start, win_end):
    rule = dict(p.split("=", 1) for p in rrule.split(";") if "=" in p)
    freq = rule.get("FREQ")
    if freq not in ("DAILY", "WEEKLY"):
        return [ev]
    interval = int(rule.get("INTERVAL", "1") or 1)
    count = int(rule["COUNT"]) if rule.get("COUNT") else None
    until = None
    if rule.get("UNTIL"):
        try:
            until, _ = _parse_dt(rule["UNTIL"], "")
        except ValueError:
            until = None
    dur = ev["end"] - ev["start"]
    out, n = [], 0
    byday = [DAYS[x[-2:]] for x in rule.get("BYDAY", "").split(",") if x[-2:] in DAYS]
    day = ev["start"]
    guard = 0
    while day <= win_end and guard < 800:
        guard += 1
        if freq == "DAILY":
            cands = [day]
            step = dt.timedelta(days=interval)
        else:
            wk0 = day - dt.timedelta(days=day.weekday())
            wds = byday or [ev["start"].weekday()]
            cands = [wk0 + dt.timedelta(days=w) for w in sorted(wds)]
            cands = [c.replace(hour=ev["start"].hour, minute=ev["start"].minute,
                               second=ev["start"].second) for c in cands]
            step = dt.timedelta(days=7 * interval)
        for c in cands:
            if c < ev["start"]:
                continue
            if until and c > until:
                return out
            n += 1
            if count and n > count:
                return out
            if c + dur >= win_start and c <= win_end:
                out.append({**ev, "start": c, "end": c + dur})
        day = (day - dt.timedelta(days=day.weekday()) + step) if freq == "WEEKLY" else day + step
    return out


def parse_ics(text, now=None, days_ahead=14):
    now = now or dt.datetime.now()
    win_start = now - dt.timedelta(hours=12)
    win_end = now + dt.timedelta(days=days_ahead)
    events, cur = [], None
    for line in _unfold(text):
        if line == "BEGIN:VEVENT":
            cur = {"params": {}}
        elif line == "END:VEVENT" and cur is not None:
            cur_ev, cur = cur, None
            if "start" not in cur_ev:
                continue
            if "end" not in cur_ev:
                cur_ev["end"] = cur_ev["start"] + (dt.timedelta(days=1) if cur_ev.get("all_day") else dt.timedelta(hours=1))
            base = {"title": cur_ev.get("title", "(No title)"), "start": cur_ev["start"],
                    "end": cur_ev["end"], "all_day": cur_ev.get("all_day", False)}
            if cur_ev.get("rrule"):
                try:
                    events.extend(_expand(base, cur_ev["rrule"], win_start, win_end))
                    continue
                except Exception:
                    pass
            if base["end"] >= win_start and base["start"] <= win_end:
                events.append(base)
        elif cur is not None and ":" in line:
            head, value = line.split(":", 1)
            name, _, params = head.partition(";")
            name = name.upper()
            try:
                if name == "SUMMARY":
                    cur["title"] = _unescape(value).strip()
                elif name == "DTSTART":
                    cur["start"], cur["all_day"] = _parse_dt(value, params)
                elif name == "DTEND":
                    cur["end"], _ = _parse_dt(value, params)
                elif name == "RRULE":
                    cur["rrule"] = value
            except ValueError:
                pass
    events.sort(key=lambda e: e["start"])
    return events


def fetch(url, ttl=300, timeout=6):
    if _CACHE["url"] == url and time.time() - _CACHE["ts"] < ttl and _CACHE["text"]:
        return _CACHE["text"]
    req = urllib.request.Request(url, headers={"User-Agent": "desk-assistant/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        text = r.read().decode("utf-8", errors="replace")
    _CACHE.update(url=url, ts=time.time(), text=text)
    return text
