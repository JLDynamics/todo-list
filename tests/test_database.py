from __future__ import annotations

import sqlite3
from pathlib import Path

from taskflow.database import Database


def test_initialize_migrates_existing_events_table(tmp_path: Path) -> None:
    path = tmp_path / "old.db"
    with sqlite3.connect(path) as connection:
        connection.execute(
            """
            CREATE TABLE tasks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                description TEXT,
                status TEXT NOT NULL DEFAULT 'pending',
                priority TEXT NOT NULL DEFAULT 'medium',
                due_at TEXT,
                completed_at TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )
        connection.execute(
            """
            CREATE TABLE events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                description TEXT,
                location TEXT,
                starts_at TEXT NOT NULL,
                ends_at TEXT NOT NULL,
                all_day INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )

    database = Database(path)
    database.initialize()

    with sqlite3.connect(path) as connection:
        event_columns = {row[1] for row in connection.execute("PRAGMA table_info(events)")}
        task_columns = {row[1] for row in connection.execute("PRAGMA table_info(tasks)")}

    assert {
        "alert_minutes_before",
        "provider",
        "external_id",
        "calendar_name",
        "sync_status",
        "sync_error",
        "last_synced_at",
    } <= event_columns
    assert {
        "provider",
        "external_id",
        "reminder_list_name",
        "sync_status",
        "sync_error",
        "last_synced_at",
    } <= task_columns
