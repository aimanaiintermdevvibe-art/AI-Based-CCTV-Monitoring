"""SQLite event store (thread safe, single file)."""
from __future__ import annotations

import json
import sqlite3
import threading
import time
from typing import Any, Iterable

from .config import DB_PATH

_SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions (
    id TEXT PRIMARY KEY,
    module TEXT NOT NULL,
    source_type TEXT NOT NULL,
    video_id TEXT,
    video_name TEXT,
    status TEXT NOT NULL,
    created_at REAL NOT NULL,
    finished_at REAL,
    base_time REAL,
    fps REAL,
    frames INTEGER DEFAULT 0,
    width INTEGER,
    height INTEGER,
    has_replay INTEGER DEFAULT 0,
    settings_json TEXT,
    summary_json TEXT
);
CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id TEXT NOT NULL,
    t_video REAL NOT NULL,
    t_wall REAL NOT NULL,
    frame INTEGER,
    category TEXT,
    type TEXT,
    subject TEXT,
    zone TEXT,
    level TEXT,
    message TEXT,
    data_json TEXT
);
CREATE INDEX IF NOT EXISTS idx_events_session ON events(session_id);
CREATE TABLE IF NOT EXISTS vehicles (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id TEXT NOT NULL,
    record_key TEXT NOT NULL,
    track_id INTEGER,
    event TEXT,
    plate TEXT,
    plate_conf REAL,
    vehicle_type TEXT,
    t_video REAL,
    t_wall REAL,
    frame INTEGER,
    duration REAL,
    snapshot TEXT,
    plate_snapshot TEXT
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_vehicles_key ON vehicles(session_id, record_key);
"""


class Database:
    def __init__(self, path=DB_PATH):
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(str(path), check_same_thread=False, timeout=30)
        self._conn.row_factory = sqlite3.Row
        with self._lock:
            self._conn.execute("PRAGMA journal_mode=WAL")
            self._conn.executescript(_SCHEMA)
            # sessions that were running when the app was closed can't resume
            self._conn.execute(
                "UPDATE sessions SET status='stopped' WHERE status IN ('running','starting')"
            )
            self._conn.commit()

    # ------------------------------------------------------------------ sessions
    def create_session(self, row: dict) -> None:
        cols = ",".join(row.keys())
        q = ",".join("?" for _ in row)
        with self._lock:
            self._conn.execute(f"INSERT INTO sessions ({cols}) VALUES ({q})", list(row.values()))
            self._conn.commit()

    def update_session(self, sid: str, **fields) -> None:
        if not fields:
            return
        sets = ",".join(f"{k}=?" for k in fields)
        with self._lock:
            self._conn.execute(f"UPDATE sessions SET {sets} WHERE id=?", [*fields.values(), sid])
            self._conn.commit()

    def get_session(self, sid: str) -> dict | None:
        with self._lock:
            r = self._conn.execute("SELECT * FROM sessions WHERE id=?", (sid,)).fetchone()
        return dict(r) if r else None

    def list_sessions(self, limit: int = 50) -> list[dict]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM sessions ORDER BY created_at DESC LIMIT ?", (limit,)
            ).fetchall()
        return [dict(r) for r in rows]

    def delete_session(self, sid: str) -> None:
        with self._lock:
            self._conn.execute("DELETE FROM events WHERE session_id=?", (sid,))
            self._conn.execute("DELETE FROM vehicles WHERE session_id=?", (sid,))
            self._conn.execute("DELETE FROM sessions WHERE id=?", (sid,))
            self._conn.commit()

    # -------------------------------------------------------------------- events
    def add_events(self, sid: str, events: Iterable[dict]) -> None:
        rows = [
            (
                sid,
                e["t"],
                e["t_wall"],
                e.get("frame"),
                e.get("category"),
                e.get("type"),
                e.get("subject"),
                e.get("zone"),
                e.get("level", "info"),
                e.get("message"),
                json.dumps(e.get("data")) if e.get("data") is not None else None,
            )
            for e in events
        ]
        if not rows:
            return
        with self._lock:
            self._conn.executemany(
                "INSERT INTO events (session_id,t_video,t_wall,frame,category,type,subject,zone,level,message,data_json)"
                " VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                rows,
            )
            self._conn.commit()

    def get_events(self, sid: str) -> list[dict]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM events WHERE session_id=? ORDER BY t_video, id", (sid,)
            ).fetchall()
        return [dict(r) for r in rows]

    # ------------------------------------------------------------------ vehicles
    def upsert_vehicle(self, sid: str, rec: dict) -> None:
        with self._lock:
            self._conn.execute(
                "INSERT INTO vehicles (session_id,record_key,track_id,event,plate,plate_conf,vehicle_type,"
                "t_video,t_wall,frame,duration,snapshot,plate_snapshot) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?) "
                "ON CONFLICT(session_id,record_key) DO UPDATE SET plate=excluded.plate, plate_conf=excluded.plate_conf,"
                " duration=excluded.duration, snapshot=excluded.snapshot, plate_snapshot=excluded.plate_snapshot,"
                " vehicle_type=excluded.vehicle_type",
                (
                    sid,
                    rec["key"],
                    rec.get("track_id"),
                    rec.get("event"),
                    rec.get("plate"),
                    rec.get("plate_conf"),
                    rec.get("vehicle_type"),
                    rec.get("t"),
                    rec.get("t_wall"),
                    rec.get("frame"),
                    rec.get("duration"),
                    rec.get("snapshot"),
                    rec.get("plate_snapshot"),
                ),
            )
            self._conn.commit()

    def get_vehicles(self, sid: str) -> list[dict]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM vehicles WHERE session_id=? ORDER BY t_video, id", (sid,)
            ).fetchall()
        return [dict(r) for r in rows]


def now() -> float:
    return time.time()


db: Database | None = None


def get_db() -> Database:
    global db
    if db is None:
        db = Database()
    return db


def row_to_public(row: dict[str, Any]) -> dict[str, Any]:
    out = dict(row)
    for k in ("settings_json", "summary_json", "data_json"):
        if k in out:
            v = out.pop(k)
            out[k.replace("_json", "")] = json.loads(v) if v else None
    return out
