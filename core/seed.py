"""Sample data. Everything seeded here is tagged source='sample' / sample=True,
shown with a visible "Sample" badge in the UI, and removable with one tap."""
import datetime as dt

SAMPLE_HISTORY = [  # (title, estimate min, actual min)
    ("Organize notes", 20, 30), ("Homework", 30, 45), ("Read paper", 40, 55), ("Make slides", 60, 90),
    ("Coding practice", 45, 60), ("Review lecture", 50, 70), ("Reply to emails", 10, 14), ("Laundry", 15, 20),
]
SAMPLE_PENDING = [  # (title, due offset days or None, estimate)
    ("Write README", 0, 30), ("Flash Pi OS", 0, 20), ("Test touchscreen", None, 15), ("Demo slides", 2, 60),
]


def load_samples(store, now=None):
    now = now or dt.datetime.now()
    for i, (title, est, act) in enumerate(SAMPLE_HISTORY):
        done = now - dt.timedelta(days=len(SAMPLE_HISTORY) - i)
        store.add_task(title, est_user_min=est, actual_min=act, status="done", source="sample",
                       created_at=(done - dt.timedelta(hours=3)).strftime("%Y-%m-%dT%H:%M:%S"),
                       done_at=done.strftime("%Y-%m-%dT%H:%M:%S"))
    for title, off, est in SAMPLE_PENDING:
        due = (now.date() + dt.timedelta(days=off)).isoformat() if off is not None else None
        store.add_task(title, due=due, est_user_min=est, source="sample")


def sample_events(now=None):
    """Relative to now so a demo always has something upcoming. Flagged sample."""
    now = now or dt.datetime.now()
    today = now.replace(hour=0, minute=0, second=0, microsecond=0)

    def at(day_off, h, m=0, mins=90):
        s = today + dt.timedelta(days=day_off, hours=h, minutes=m)
        return {"title": "", "start": s, "end": s + dt.timedelta(minutes=mins), "all_day": False, "sample": True}

    rows = []
    if now.hour < 14:
        rows.append((at(0, 15), "Class"))
    rows += [(at(1, 10, 0, 60), "Group meeting"), (at(1, 16, 30, 60), "Lab hours"),
             (at(2, 11, 0, 90), "Class"), (at(4, 14, 0, 60), "Assignment due")]
    out = []
    for e, title in rows:
        e["title"] = title
        out.append(e)
    return out
