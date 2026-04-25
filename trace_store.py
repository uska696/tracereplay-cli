"""SQLite persistence for replayed HTTP traces."""

import json
import sqlite3
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS traces (
    id TEXT PRIMARY KEY,
    method TEXT NOT NULL,
    url TEXT NOT NULL,
    headers TEXT NOT NULL DEFAULT '{}',
    body TEXT,
    expected_status INTEGER NOT NULL DEFAULT 200,
    attempts INTEGER NOT NULL DEFAULT 0,
    last_status INTEGER,
    last_error TEXT,
    replayed INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS attempts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    trace_id TEXT NOT NULL,
    attempt INTEGER NOT NULL,
    status INTEGER,
    error TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (trace_id) REFERENCES traces (id)
);
"""


class TraceStore:
    """Thin wrapper around a SQLite file holding traces and their attempts."""

    def __init__(self, path):
        self.path = str(path)
        if self.path != ":memory:":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(self.path)
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(SCHEMA)

    def close(self):
        self.conn.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc_info):
        self.close()

    def upsert(self, trace):
        """Insert a trace or refresh its request fields on conflict."""
        self.conn.execute(
            """INSERT INTO traces (id, method, url, headers, body, expected_status)
               VALUES (?, ?, ?, ?, ?, ?)
               ON CONFLICT(id) DO UPDATE SET
                 method = excluded.method,
                 url = excluded.url,
                 headers = excluded.headers,
                 body = excluded.body,
                 expected_status = excluded.expected_status""",
            (
                trace["id"],
                str(trace.get("method", "GET")).upper(),
                trace["url"],
                json.dumps(trace.get("headers", {}), sort_keys=True),
                trace.get("body"),
                int(trace.get("status", 200)),
            ),
        )
        self.conn.commit()

    def pending(self, limit=None):
        """Return traces that have not been marked as replayed yet."""
        sql = "SELECT * FROM traces WHERE replayed = 0 ORDER BY rowid"
        params = ()
        if limit is not None:
            sql += " LIMIT ?"
            params = (limit,)
        return [dict(row) for row in self.conn.execute(sql, params)]

    def record_attempt(self, trace_id, attempt, status, error):
        """Append one attempt and mirror the outcome onto the trace row."""
        self.conn.execute(
            "INSERT INTO attempts (trace_id, attempt, status, error) VALUES (?, ?, ?, ?)",
            (trace_id, attempt, status, error),
        )
        self.conn.execute(
            "UPDATE traces SET attempts = ?, last_status = ?, last_error = ? WHERE id = ?",
            (attempt, status, error, trace_id),
        )
        self.conn.commit()

    def mark_replayed(self, trace_id):
        self.conn.execute("UPDATE traces SET replayed = 1 WHERE id = ?", (trace_id,))
        self.conn.commit()

    def attempt_count(self, trace_id):
        row = self.conn.execute(
            "SELECT COUNT(*) AS total FROM attempts WHERE trace_id = ?", (trace_id,)
        ).fetchone()
        return int(row["total"])
