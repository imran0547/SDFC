"""SQLite log of every request, so the request stream can be measured."""
from __future__ import annotations

import sqlite3
import statistics
import time
from collections import Counter
from contextlib import contextmanager

SCHEMA = """
CREATE TABLE IF NOT EXISTS requests (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at REAL NOT NULL,
    channel TEXT NOT NULL,
    thread_ts TEXT NOT NULL,
    user_id TEXT NOT NULL,
    text TEXT NOT NULL,
    category TEXT,
    system TEXT,
    urgency TEXT,
    proposed_action TEXT,
    confidence REAL,
    triage_json TEXT,
    status TEXT NOT NULL DEFAULT 'open',
    resolved_at REAL,
    resolved_by TEXT,
    resolution TEXT
);
CREATE INDEX IF NOT EXISTS idx_requests_created ON requests(created_at);
"""
# open -> awaiting_approval -> executing -> resolved | routed | failed ; or -> rejected
DONE = ("resolved", "routed", "rejected")
REPEAT_WINDOW_DAYS = 30


class Store:
    def __init__(self, path: str = "triage.db"):
        self.path = path
        with self._conn() as c:
            c.executescript(SCHEMA)

    @contextmanager
    def _conn(self):
        conn = sqlite3.connect(self.path, timeout=10)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    def add(self, channel: str, thread_ts: str, user_id: str, text: str, now: float | None = None) -> int:
        with self._conn() as c:
            cur = c.execute(
                "INSERT INTO requests (created_at, channel, thread_ts, user_id, text) VALUES (?,?,?,?,?)",
                (now or time.time(), channel, thread_ts, user_id, text))
            return int(cur.lastrowid)

    def save_triage(self, request_id: int, triage) -> None:
        with self._conn() as c:
            c.execute(
                "UPDATE requests SET category=?, system=?, urgency=?, proposed_action=?, confidence=?,"
                " triage_json=?, status='awaiting_approval' WHERE id=?",
                (triage.category, triage.system, triage.urgency, triage.proposed_action,
                 triage.confidence, triage.to_json(), request_id))

    def claim(self, request_id: int) -> bool:
        """Move awaiting_approval -> executing exactly once, so a double click acts once."""
        with self._conn() as c:
            cur = c.execute("UPDATE requests SET status='executing' WHERE id=? AND status='awaiting_approval'",
                            (request_id,))
            return cur.rowcount == 1

    def finish(self, request_id: int, status: str, by: str, resolution: str, now: float | None = None) -> None:
        with self._conn() as c:
            c.execute("UPDATE requests SET status=?, resolved_by=?, resolution=?, resolved_at=? WHERE id=?",
                      (status, by, resolution[:1000], now or time.time(), request_id))

    def get(self, request_id: int) -> dict | None:
        with self._conn() as c:
            row = c.execute("SELECT * FROM requests WHERE id=?", (request_id,)).fetchone()
            return dict(row) if row else None

    def stats(self, days: int = 7, now: float | None = None) -> dict:
        """Volume, time to resolve, repeat rate and top themes for the last `days` days.

        A request counts as a repeat when the same category and system were already
        seen in the REPEAT_WINDOW_DAYS before it: the same problem showing up again.
        """
        now = now or time.time()
        start = now - days * 86400
        with self._conn() as c:
            rows = [dict(r) for r in c.execute(
                "SELECT * FROM requests WHERE created_at >= ? AND category IS NOT NULL ORDER BY created_at",
                (start - REPEAT_WINDOW_DAYS * 86400,))]
        in_window = [r for r in rows if r["created_at"] >= start]
        repeats = 0
        for r in in_window:
            earlier = r["created_at"] - REPEAT_WINDOW_DAYS * 86400
            if any(o["category"] == r["category"] and o["system"] == r["system"]
                   and earlier <= o["created_at"] < r["created_at"] for o in rows):
                repeats += 1
        minutes = [(r["resolved_at"] - r["created_at"]) / 60 for r in in_window
                   if r["status"] in ("resolved", "routed") and r["resolved_at"]]
        themes = Counter((r["category"], r["system"]) for r in in_window).most_common(5)
        return {
            "days": days,
            "volume": len(in_window),
            "closed": sum(r["status"] in DONE for r in in_window),
            "median_minutes_to_resolve": round(statistics.median(minutes), 1) if minutes else None,
            "repeat_rate": round(repeats / len(in_window), 3) if in_window else 0.0,
            "top_themes": [{"category": c, "system": s, "count": n} for (c, s), n in themes],
        }
