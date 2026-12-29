"""SQLite storage. One connection shared across threads, guarded by a lock."""
import json
import sqlite3
import threading
from pathlib import Path
from typing import Any

SCHEMA = """
CREATE TABLE IF NOT EXISTS settings (
  key   TEXT PRIMARY KEY,
  value TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS recordings (  -- what the hub has, as last seen
  id     INTEGER PRIMARY KEY AUTOINCREMENT,  -- never reused, since clips are kept by it
  camera INTEGER NOT NULL,
  starts INTEGER NOT NULL,
  ends   INTEGER NOT NULL,
  file   TEXT NOT NULL,                  -- the hub's name for it
  kinds  TEXT NOT NULL DEFAULT '',       -- "person,vehicle", when the hub says so with the recording
  UNIQUE (camera, starts)
);
CREATE INDEX IF NOT EXISTS recordings_by_time ON recordings (starts);
CREATE TABLE IF NOT EXISTS detections (  -- what a camera recognised, and when. Labels the recordings around it
  camera INTEGER NOT NULL,
  kind   TEXT NOT NULL,
  starts INTEGER NOT NULL,
  ends   INTEGER,
  PRIMARY KEY (camera, kind, starts)
) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS detections_by_time ON detections (camera, starts);
"""


class Database:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
        self._conn.row_factory = sqlite3.Row
        self._lock = threading.RLock()
        with self._lock:
            self._conn.execute("PRAGMA journal_mode=WAL")
            self._conn.execute("PRAGMA foreign_keys=ON")
            self._conn.executescript(SCHEMA)

    def query(self, sql: str, params: tuple | list = ()) -> list[dict]:
        with self._lock:
            return [dict(r) for r in self._conn.execute(sql, params).fetchall()]

    def many(self, statements: list[tuple[str, tuple]]) -> None:
        """All of them, or none."""
        with self._lock:
            self._conn.execute("BEGIN")
            try:
                for sql, params in statements:
                    self._conn.execute(sql, params)
            except BaseException:
                self._conn.execute("ROLLBACK")
                raise
            self._conn.execute("COMMIT")

    def get_setting(self, key: str, default: Any = None) -> Any:
        rows = self.query("SELECT value FROM settings WHERE key = ?", (key,))
        return json.loads(rows[0]["value"]) if rows else default

    def set_setting(self, key: str, value: Any) -> None:
        self.query("INSERT INTO settings (key, value) VALUES (?, ?) "
                   "ON CONFLICT(key) DO UPDATE SET value = excluded.value", (key, json.dumps(value)))
