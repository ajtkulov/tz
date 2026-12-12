"""libSQL connection and schema."""

from __future__ import annotations

import threading
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import libsql

from app.settings import Settings


SCHEMA = """
CREATE TABLE IF NOT EXISTS events (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS participants (
    id TEXT PRIMARY KEY,
    event_id TEXT NOT NULL,
    username TEXT NOT NULL,
    username_key TEXT NOT NULL,
    password_hash TEXT,
    timezone TEXT NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE (event_id, username_key),
    FOREIGN KEY (event_id) REFERENCES events(id)
);

CREATE TABLE IF NOT EXISTS selections (
    participant_id TEXT NOT NULL,
    slot_start_utc TEXT NOT NULL,
    PRIMARY KEY (participant_id, slot_start_utc),
    FOREIGN KEY (participant_id) REFERENCES participants(id)
);

CREATE INDEX IF NOT EXISTS selections_slot ON selections(slot_start_utc);
"""


class Database:
    def __init__(self, conn: libsql.Connection, remote: bool) -> None:
        self.conn = conn
        self.remote = remote
        self._lock = threading.Lock()

    @classmethod
    def open(cls, settings: Settings) -> Database:
        path = Path(settings.database_path)
        if str(path) != ":memory:":
            path.parent.mkdir(parents=True, exist_ok=True)
        remote = bool(settings.turso_database_url)
        conn = libsql.connect(
            settings.database_path,
            sync_url=settings.turso_database_url,
            auth_token=settings.turso_auth_token or "",
            _check_same_thread=False,
        )
        db = cls(conn, remote=remote)
        with db._lock:
            db.conn.execute("PRAGMA foreign_keys = ON")
        if remote:
            db.sync()
        return db

    def sync(self) -> None:
        if not self.remote:
            return
        with self._lock:
            self.conn.sync()

    def apply_schema(self) -> None:
        with self._lock:
            self.conn.executescript(SCHEMA)
            self._migrate_events()
            self.conn.commit()
            if self.remote:
                self.conn.sync()

    def _migrate_events(self) -> None:
        """Drop the old event window. Availability belongs to each person, not the event."""
        columns = {row[1] for row in self.conn.execute("PRAGMA table_info(events)").fetchall()}
        if "date_start" not in columns and "reference_timezone" not in columns:
            return
        self.conn.execute("PRAGMA foreign_keys = OFF")
        try:
            self.conn.execute("DROP TABLE IF EXISTS events_next")
            self.conn.execute(
                """
                CREATE TABLE events_next (
                    id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )
                """
            )
            self.conn.execute(
                "INSERT INTO events_next (id, title, created_at) SELECT id, title, created_at FROM events"
            )
            self.conn.execute("DROP TABLE events")
            self.conn.execute("ALTER TABLE events_next RENAME TO events")
        finally:
            self.conn.execute("PRAGMA foreign_keys = ON")

    def execute(self, sql: str, params: tuple = ()) -> None:
        with self._lock:
            self.conn.execute(sql, params)
            self.conn.commit()
            if self.remote:
                self.conn.sync()

    def query(self, sql: str, params: tuple = ()) -> list[dict]:
        with self._lock:
            cursor = self.conn.execute(sql, params)
            description = cursor.description or ()
            columns = [column[0] for column in description]
            return [dict(zip(columns, row)) for row in cursor.fetchall()]

    def query_one(self, sql: str, params: tuple = ()) -> dict | None:
        rows = self.query(sql, params)
        return rows[0] if rows else None

    @contextmanager
    def transaction(self) -> Iterator[libsql.Connection]:
        self._lock.acquire()
        try:
            self.conn.execute("BEGIN")
            try:
                yield self.conn
                self.conn.commit()
            except Exception:
                self.conn.rollback()
                raise
            if self.remote:
                self.conn.sync()
        finally:
            self._lock.release()
