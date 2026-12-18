"""SQLite storage. One short-lived connection per call keeps it thread-safe."""
import contextlib
import datetime as dt
import json
import sqlite3
from pathlib import Path

ISO = "%Y-%m-%dT%H:%M:%S"

SCHEMA = """
CREATE TABLE IF NOT EXISTS tasks(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  title TEXT NOT NULL,
  due TEXT,
  est_user_min INTEGER,
  actual_min INTEGER,
  status TEXT NOT NULL DEFAULT 'pending',
  created_at TEXT NOT NULL,
  done_at TEXT,
  timer_started_at TEXT,
  timer_accum_sec INTEGER NOT NULL DEFAULT 0,
  subtasks TEXT NOT NULL DEFAULT '[]',
  source TEXT NOT NULL DEFAULT 'real'
);
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS events(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  title TEXT NOT NULL,
  start TEXT NOT NULL,
  end TEXT NOT NULL,
  all_day INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS chat(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  role TEXT NOT NULL,
  text TEXT NOT NULL,
  meta TEXT,
  ts TEXT NOT NULL
);
"""

UPDATABLE = {
    "title", "due", "est_user_min", "actual_min", "status", "done_at",
    "timer_started_at", "timer_accum_sec", "subtasks",
}


def now_iso(now=None):
    return (now or dt.datetime.now()).strftime(ISO)


def parse_iso(s):
    return dt.datetime.strptime(s, ISO)


class Store:
    def __init__(self, path):
        self.path = str(path)
        Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        with self._c() as c:
            c.executescript(SCHEMA)

    @contextlib.contextmanager
    def _c(self):
        conn = sqlite3.connect(self.path, timeout=10)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    @staticmethod
    def _row(r):
        if r is None:
            return None
        d = dict(r)
        try:
            d["subtasks"] = json.loads(d.get("subtasks") or "[]")
        except ValueError:
            d["subtasks"] = []
        return d

    # tasks -------------------------------------------------------------
    def add_task(self, title, due=None, est_user_min=None, source="real",
                 subtasks=None, status="pending", actual_min=None,
                 created_at=None, done_at=None):
        with self._c() as c:
            cur = c.execute(
                "INSERT INTO tasks(title,due,est_user_min,actual_min,status,created_at,done_at,subtasks,source)"
                " VALUES(?,?,?,?,?,?,?,?,?)",
                (title, due, est_user_min, actual_min, status,
                 created_at or now_iso(), done_at,
                 json.dumps(subtasks or [], ensure_ascii=False), source),
            )
            return cur.lastrowid

    def get_task(self, tid):
        with self._c() as c:
            return self._row(c.execute("SELECT * FROM tasks WHERE id=?", (tid,)).fetchone())

    def list_tasks(self, status=None):
        sql = "SELECT * FROM tasks"
        args = []
        if status:
            sql += " WHERE status=?"
            args.append(status)
        sql += (" ORDER BY CASE status WHEN 'pending' THEN 0 ELSE 1 END,"
                " CASE WHEN due IS NULL THEN 1 ELSE 0 END, due, id")
        with self._c() as c:
            return [self._row(r) for r in c.execute(sql, args).fetchall()]

    def update_task(self, tid, **fields):
        sets, args = [], []
        for k, v in fields.items():
            if k not in UPDATABLE:
                continue
            if k == "subtasks":
                v = json.dumps(v, ensure_ascii=False)
            sets.append(f"{k}=?")
            args.append(v)
        if not sets:
            return
        args.append(tid)
        with self._c() as c:
            c.execute(f"UPDATE tasks SET {', '.join(sets)} WHERE id=?", args)

    def delete_task(self, tid):
        with self._c() as c:
            c.execute("DELETE FROM tasks WHERE id=?", (tid,))

    def history(self):
        """Completed tasks that have both a user estimate and an actual time."""
        with self._c() as c:
            rows = c.execute(
                "SELECT est_user_min, actual_min, source FROM tasks"
                " WHERE status='done' AND est_user_min>0 AND actual_min>0"
            ).fetchall()
        return [dict(r) for r in rows]

    def count_samples(self):
        with self._c() as c:
            return c.execute("SELECT COUNT(*) FROM tasks WHERE source='sample'").fetchone()[0]

    def delete_samples(self):
        with self._c() as c:
            c.execute("DELETE FROM tasks WHERE source='sample'")

    # local events (added on the Pi; Google Calendar events are read-only and never stored)
    def add_event(self, title, start, end, all_day=False):
        with self._c() as c:
            cur = c.execute("INSERT INTO events(title,start,end,all_day,created_at) VALUES(?,?,?,?,?)",
                            (title, start, end, 1 if all_day else 0, now_iso()))
            return cur.lastrowid

    def get_event(self, eid):
        with self._c() as c:
            r = c.execute("SELECT * FROM events WHERE id=?", (eid,)).fetchone()
        return dict(r) if r else None

    def list_events(self):
        with self._c() as c:
            return [dict(r) for r in c.execute("SELECT * FROM events ORDER BY start, id").fetchall()]

    def update_event(self, eid, title, start, end, all_day):
        with self._c() as c:
            c.execute("UPDATE events SET title=?, start=?, end=?, all_day=? WHERE id=?",
                      (title, start, end, 1 if all_day else 0, eid))

    def delete_event(self, eid):
        with self._c() as c:
            c.execute("DELETE FROM events WHERE id=?", (eid,))

    # settings ----------------------------------------------------------
    def get_setting(self, key, default=None):
        with self._c() as c:
            r = c.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
        return r["value"] if r else default

    def set_setting(self, key, value):
        with self._c() as c:
            c.execute("INSERT INTO settings(key,value) VALUES(?,?)"
                      " ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, value))

    # chat --------------------------------------------------------------
    def add_chat(self, role, text, meta=None):
        with self._c() as c:
            c.execute("INSERT INTO chat(role,text,meta,ts) VALUES(?,?,?,?)",
                      (role, text, json.dumps(meta, ensure_ascii=False) if meta else None, now_iso()))

    def list_chat(self, limit=30):
        with self._c() as c:
            rows = c.execute("SELECT * FROM chat ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
        out = []
        for r in reversed(rows):
            d = dict(r)
            d["meta"] = json.loads(d["meta"]) if d.get("meta") else None
            out.append(d)
        return out

    def clear_chat(self):
        with self._c() as c:
            c.execute("DELETE FROM chat")
