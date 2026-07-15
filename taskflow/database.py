"""SQLite connection and schema management."""

from __future__ import annotations

import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator


SCHEMA = """
CREATE TABLE IF NOT EXISTS tasks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    description TEXT,
    status TEXT NOT NULL DEFAULT 'pending'
        CHECK (status IN ('pending', 'in_progress', 'completed', 'cancelled')),
    priority TEXT NOT NULL DEFAULT 'medium'
        CHECK (priority IN ('low', 'medium', 'high')),
    due_at TEXT,
    completed_at TEXT,
    provider TEXT NOT NULL DEFAULT 'local',
    external_id TEXT,
    reminder_list_name TEXT,
    sync_status TEXT NOT NULL DEFAULT 'local',
    sync_error TEXT,
    last_synced_at TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_tasks_status ON tasks(status);
CREATE INDEX IF NOT EXISTS idx_tasks_due_at ON tasks(due_at);

CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    description TEXT,
    location TEXT,
    starts_at TEXT NOT NULL,
    ends_at TEXT NOT NULL,
    all_day INTEGER NOT NULL DEFAULT 0 CHECK (all_day IN (0, 1)),
    alert_minutes_before TEXT NOT NULL DEFAULT '[]',
    provider TEXT NOT NULL DEFAULT 'local',
    external_id TEXT,
    calendar_name TEXT,
    sync_status TEXT NOT NULL DEFAULT 'local',
    sync_error TEXT,
    last_synced_at TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    CHECK (ends_at > starts_at)
);

CREATE INDEX IF NOT EXISTS idx_events_time_range ON events(starts_at, ends_at);
"""


def default_database_path() -> Path:
    configured = os.environ.get("TASKFLOW_DB_PATH")
    if configured:
        return Path(configured).expanduser()
    return Path.home() / ".local" / "share" / "taskflow" / "taskflow.db"


class Database:
    def __init__(self, path: str | Path | None = None) -> None:
        self.path = Path(path).expanduser() if path is not None else default_database_path()
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.path, timeout=5)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA busy_timeout = 5000")
        connection.execute("PRAGMA journal_mode = WAL")
        return connection

    def initialize(self) -> None:
        with self.transaction() as connection:
            connection.executescript(SCHEMA)
            self._migrate_task_sync_columns(connection)
            self._migrate_event_sync_columns(connection)
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_tasks_external_id ON tasks(external_id)"
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_events_external_id ON events(external_id)"
            )

    @staticmethod
    def _migrate_task_sync_columns(connection: sqlite3.Connection) -> None:
        existing = {
            row["name"] for row in connection.execute("PRAGMA table_info(tasks)").fetchall()
        }
        columns = {
            "provider": "TEXT NOT NULL DEFAULT 'local'",
            "external_id": "TEXT",
            "reminder_list_name": "TEXT",
            "sync_status": "TEXT NOT NULL DEFAULT 'local'",
            "sync_error": "TEXT",
            "last_synced_at": "TEXT",
        }

        for name, definition in columns.items():
            if name not in existing:
                connection.execute(f"ALTER TABLE tasks ADD COLUMN {name} {definition}")

    @staticmethod
    def _migrate_event_sync_columns(connection: sqlite3.Connection) -> None:
        existing = {
            row["name"] for row in connection.execute("PRAGMA table_info(events)").fetchall()
        }
        columns = {
            "alert_minutes_before": "TEXT NOT NULL DEFAULT '[]'",
            "provider": "TEXT NOT NULL DEFAULT 'local'",
            "external_id": "TEXT",
            "calendar_name": "TEXT",
            "sync_status": "TEXT NOT NULL DEFAULT 'local'",
            "sync_error": "TEXT",
            "last_synced_at": "TEXT",
        }

        for name, definition in columns.items():
            if name not in existing:
                connection.execute(f"ALTER TABLE events ADD COLUMN {name} {definition}")

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        connection = self.connect()
        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()
