"""SQLite storage for generation history, the error log, recordings and training runs."""

from __future__ import annotations

import json
import sqlite3
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .config import get_settings

SCHEMA = """
CREATE TABLE IF NOT EXISTS history (
    id TEXT PRIMARY KEY,
    created_at TEXT NOT NULL,
    status TEXT NOT NULL,
    text TEXT NOT NULL,
    language TEXT NOT NULL,
    voice_id TEXT NOT NULL,
    voice_name TEXT,
    settings TEXT NOT NULL,
    files TEXT,
    duration_s REAL,
    elapsed_s REAL,
    warnings TEXT,
    error TEXT
);
CREATE INDEX IF NOT EXISTS history_created ON history(created_at DESC);
CREATE TABLE IF NOT EXISTS errors (
    id TEXT PRIMARY KEY,
    created_at TEXT NOT NULL,
    source TEXT NOT NULL,
    code TEXT NOT NULL,
    category TEXT NOT NULL,
    title TEXT NOT NULL,
    description TEXT NOT NULL,
    reason TEXT,
    solution TEXT,
    technical TEXT,
    context TEXT,
    app_version TEXT,
    platform TEXT,
    count INTEGER NOT NULL DEFAULT 1,
    last_seen TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS errors_seen ON errors(last_seen DESC);
CREATE TABLE IF NOT EXISTS recordings (
    id TEXT PRIMARY KEY,
    created_at TEXT NOT NULL,
    source_path TEXT NOT NULL,
    gender TEXT NOT NULL,
    processed_path TEXT,
    report TEXT NOT NULL,
    usable INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS training_runs (
    id TEXT PRIMARY KEY,
    created_at TEXT NOT NULL,
    status TEXT NOT NULL,
    config TEXT NOT NULL,
    log_path TEXT,
    checkpoints TEXT,
    error TEXT
);
"""


HISTORY_COLUMNS = {
    "status",
    "text",
    "language",
    "voice_id",
    "voice_name",
    "settings",
    "files",
    "duration_s",
    "elapsed_s",
    "warnings",
    "error",
}
TRAINING_COLUMNS = {"status", "config", "log_path", "checkpoints", "error"}


def _column(name: str, allowed: set[str]) -> str:
    """Column names in UPDATE statements come from code, never from requests; refuse anything unexpected."""
    if name not in allowed:
        raise ValueError(f"Unknown column: {name!r}")
    return name


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Database:
    def __init__(self, path: Path | None = None):
        self.path = Path(path or get_settings().db_path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        with self._conn() as c:
            c.executescript(SCHEMA)

    def _conn(self) -> sqlite3.Connection:
        c = sqlite3.connect(self.path, timeout=10)
        c.row_factory = sqlite3.Row
        return c

    def execute(self, sql: str, params: tuple = ()) -> None:
        with self._lock, self._conn() as c:
            c.execute(sql, params)

    def query(self, sql: str, params: tuple = ()) -> list[dict]:
        with self._lock, self._conn() as c:
            return [dict(r) for r in c.execute(sql, params).fetchall()]

    # ----- history -----
    def add_history(self, hid: str, text: str, language: str, voice_id: str, voice_name: str, settings: dict) -> None:
        self.execute(
            "INSERT INTO history (id, created_at, status, text, language, voice_id, voice_name, settings) "
            "VALUES (?,?,?,?,?,?,?,?)",
            (hid, now(), "queued", text, language, voice_id, voice_name, json.dumps(settings)),
        )

    def update_history(self, hid: str, **fields) -> None:
        if not fields:
            return
        for k in ("files", "warnings", "settings"):
            if k in fields and not isinstance(fields[k], str):
                fields[k] = json.dumps(fields[k], ensure_ascii=False)
        cols = ", ".join(f"{_column(k, HISTORY_COLUMNS)}=?" for k in fields)
        self.execute(f"UPDATE history SET {cols} WHERE id=?", (*fields.values(), hid))  # noqa: S608 - whitelisted columns

    def list_history(self, limit: int = 100, offset: int = 0, q: str | None = None) -> list[dict]:
        if q:
            like = "%" + q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
            rows = self.query(
                "SELECT * FROM history WHERE text LIKE ? ESCAPE '\\' OR voice_name LIKE ? ESCAPE '\\' "
                "ORDER BY created_at DESC, rowid DESC LIMIT ? OFFSET ?",
                (like, like, limit, offset),
            )
        else:
            rows = self.query(
                "SELECT * FROM history ORDER BY created_at DESC, rowid DESC LIMIT ? OFFSET ?", (limit, offset)
            )
        return [self._decode(r) for r in rows]

    def count_history(self) -> int:
        return int(self.query("SELECT COUNT(*) AS n FROM history")[0]["n"])

    def clear_history(self) -> list[dict]:
        rows = [self._decode(r) for r in self.query("SELECT * FROM history")]
        self.execute("DELETE FROM history")
        return rows

    def get_history(self, hid: str) -> dict | None:
        rows = self.query("SELECT * FROM history WHERE id=?", (hid,))
        return self._decode(rows[0]) if rows else None

    def delete_history(self, hid: str) -> dict | None:
        row = self.get_history(hid)
        if row:
            self.execute("DELETE FROM history WHERE id=?", (hid,))
        return row

    @staticmethod
    def _decode(r: dict) -> dict:
        for k in ("settings", "files", "warnings", "report", "config", "checkpoints"):
            if k in r and isinstance(r[k], str):
                try:
                    r[k] = json.loads(r[k])
                except json.JSONDecodeError:
                    pass
        return r

    # ----- error log -----
    ERROR_LIMIT = 2000

    def add_error(self, row: dict) -> dict:
        """Store an error. The same error (code, source, context, description) within 10 minutes only raises its
        count, so a failing loop cannot flood the log. Returns the stored row."""
        cutoff = (datetime.now(timezone.utc) - timedelta(minutes=10)).isoformat(timespec="seconds")
        with self._lock, self._conn() as c:
            dup = c.execute(
                "SELECT id, count FROM errors WHERE code=? AND source=? AND IFNULL(context,'')=? AND description=? "
                "AND last_seen >= ? ORDER BY last_seen DESC LIMIT 1",
                (row["code"], row["source"], row.get("context") or "", row["description"], cutoff),
            ).fetchone()
            if dup:
                c.execute(
                    "UPDATE errors SET count=count+1, last_seen=?, technical=? WHERE id=?",
                    (row["created_at"], row.get("technical"), dup["id"]),
                )
                rid = dup["id"]
            else:
                cols = (
                    "id",
                    "created_at",
                    "source",
                    "code",
                    "category",
                    "title",
                    "description",
                    "reason",
                    "solution",
                    "technical",
                    "context",
                    "app_version",
                    "platform",
                )
                c.execute(
                    f"INSERT INTO errors ({', '.join(cols)}, last_seen) VALUES ({', '.join('?' * len(cols))}, ?)",  # noqa: S608 - constant columns
                    (*(row.get(k) for k in cols), row["created_at"]),
                )
                rid = row["id"]
                c.execute(
                    "DELETE FROM errors WHERE id IN (SELECT id FROM errors ORDER BY last_seen DESC LIMIT -1 OFFSET ?)",
                    (self.ERROR_LIMIT,),
                )
            return dict(c.execute("SELECT * FROM errors WHERE id=?", (rid,)).fetchone())

    def list_errors(
        self, limit: int = 200, category: str | None = None, q: str | None = None, source: str | None = None
    ) -> list[dict]:
        where, params = [], []
        if category:
            where.append("category=?")
            params.append(category)
        if source:
            where.append("source=?")
            params.append(source)
        if q:
            like = "%" + q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
            where.append("(title LIKE ? ESCAPE '\\' OR description LIKE ? ESCAPE '\\' OR code LIKE ? ESCAPE '\\')")
            params += [like, like, like]
        sql = "SELECT * FROM errors" + (" WHERE " + " AND ".join(where) if where else "")  # noqa: S608 - constant clauses, values bound
        return self.query(sql + " ORDER BY last_seen DESC, rowid DESC LIMIT ?", (*params, limit))

    def error_counts(self) -> dict:
        rows = self.query("SELECT category, COUNT(*) AS n FROM errors GROUP BY category")
        return {r["category"]: int(r["n"]) for r in rows}

    def delete_error(self, eid: str) -> bool:
        with self._lock, self._conn() as c:
            return c.execute("DELETE FROM errors WHERE id=?", (eid,)).rowcount > 0

    def clear_errors(self) -> int:
        with self._lock, self._conn() as c:
            return c.execute("DELETE FROM errors").rowcount

    # ----- recordings -----
    def upsert_recording(
        self, rid: str, source: str, gender: str, processed: str | None, report: dict, usable: bool
    ) -> None:
        self.execute(
            "INSERT OR REPLACE INTO recordings (id, created_at, source_path, gender, processed_path, report, usable) "
            "VALUES (?,?,?,?,?,?,?)",
            (rid, now(), source, gender, processed, json.dumps(report, ensure_ascii=False), int(usable)),
        )

    def list_recordings(self) -> list[dict]:
        return [self._decode(r) for r in self.query("SELECT * FROM recordings ORDER BY created_at DESC")]

    # ----- training -----
    def add_training_run(self, tid: str, config: dict, log_path: str) -> None:
        self.execute(
            "INSERT INTO training_runs (id, created_at, status, config, log_path, checkpoints) VALUES (?,?,?,?,?,?)",
            (tid, now(), "queued", json.dumps(config), log_path, "[]"),
        )

    def update_training_run(self, tid: str, **fields) -> None:
        for k in ("checkpoints", "config"):
            if k in fields and not isinstance(fields[k], str):
                fields[k] = json.dumps(fields[k])
        cols = ", ".join(f"{_column(k, TRAINING_COLUMNS)}=?" for k in fields)
        self.execute(f"UPDATE training_runs SET {cols} WHERE id=?", (*fields.values(), tid))  # noqa: S608 - whitelisted columns

    def list_training_runs(self) -> list[dict]:
        return [self._decode(r) for r in self.query("SELECT * FROM training_runs ORDER BY created_at DESC")]


_db: Database | None = None


def get_db() -> Database:
    global _db
    if _db is None:
        _db = Database()
    return _db
