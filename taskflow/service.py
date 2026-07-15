"""TaskFlow business logic, independent of the MCP transport."""

from __future__ import annotations

import json
import sqlite3
from contextlib import closing
from typing import Any

from taskflow.database import Database
from taskflow.integrations.base import (
    CalendarAdapter,
    CalendarSyncResult,
    ReminderAdapter,
    ReminderSyncResult,
)
from taskflow.validation import (
    TASK_PRIORITIES,
    TASK_STATUSES,
    TaskFlowError,
    alert_minutes,
    choice,
    optional_text,
    optional_timestamp,
    positive_id,
    required_text,
    result_limit,
    timestamp,
    utc_now,
)

Record = dict[str, Any]


class TaskFlowService:
    def __init__(
        self,
        database: Database,
        calendar_adapter: CalendarAdapter | None = None,
        reminder_adapter: ReminderAdapter | None = None,
    ) -> None:
        self.database = database
        self.calendar_adapter = calendar_adapter
        self.reminder_adapter = reminder_adapter
        self.database.initialize()

    @staticmethod
    def _record(row: sqlite3.Row) -> Record:
        record = dict(row)
        if "all_day" in record:
            record["all_day"] = bool(record["all_day"])
        if "alert_minutes_before" in record:
            raw_alerts = record["alert_minutes_before"]
            if isinstance(raw_alerts, str):
                try:
                    record["alert_minutes_before"] = json.loads(raw_alerts)
                except json.JSONDecodeError:
                    record["alert_minutes_before"] = []
        return record

    @staticmethod
    def _one(connection: sqlite3.Connection, table: str, record_id: int) -> sqlite3.Row:
        row = connection.execute(f"SELECT * FROM {table} WHERE id = ?", (record_id,)).fetchone()
        if row is None:
            singular = "task" if table == "tasks" else "event"
            raise TaskFlowError(f"{singular} {record_id} was not found")
        return row

    def _task_sync_succeeded(
        self,
        task_id: int,
        result: ReminderSyncResult,
    ) -> Record:
        now = utc_now()
        with self.database.transaction() as connection:
            connection.execute(
                """
                UPDATE tasks
                SET external_id = ?, reminder_list_name = ?, sync_status = 'synced',
                    sync_error = NULL, last_synced_at = ?
                WHERE id = ?
                """,
                (result.external_id, result.list_name, now, task_id),
            )
            return self._record(self._one(connection, "tasks", task_id))

    def _task_sync_failed(self, task_id: int, error: Exception | str) -> Record:
        message = str(error).strip() or "unknown Apple Reminders error"
        message = message[:2000]
        with self.database.transaction() as connection:
            connection.execute(
                """
                UPDATE tasks
                SET sync_status = 'failed', sync_error = ?
                WHERE id = ?
                """,
                (message, task_id),
            )
            return self._record(self._one(connection, "tasks", task_id))

    def _sync_created_task(self, task: Record) -> Record:
        if self.reminder_adapter is None:
            return self._task_sync_failed(
                task["id"],
                "Apple Reminders integration is disabled",
            )
        try:
            result = self.reminder_adapter.create_task(task)
        except Exception as exc:
            return self._task_sync_failed(task["id"], exc)
        return self._task_sync_succeeded(task["id"], result)

    def _sync_updated_task(self, task: Record) -> Record:
        if self.reminder_adapter is None:
            return self._task_sync_failed(
                task["id"],
                "Apple Reminders integration is disabled",
            )
        try:
            if task.get("external_id"):
                result = self.reminder_adapter.update_task(task)
            else:
                result = self.reminder_adapter.create_task(task)
        except Exception as exc:
            return self._task_sync_failed(task["id"], exc)
        return self._task_sync_succeeded(task["id"], result)

    def _event_sync_succeeded(
        self,
        event_id: int,
        result: CalendarSyncResult,
    ) -> Record:
        now = utc_now()
        with self.database.transaction() as connection:
            connection.execute(
                """
                UPDATE events
                SET external_id = ?, calendar_name = ?, sync_status = 'synced',
                    sync_error = NULL, last_synced_at = ?
                WHERE id = ?
                """,
                (result.external_id, result.calendar_name, now, event_id),
            )
            return self._record(self._one(connection, "events", event_id))

    def _event_sync_failed(self, event_id: int, error: Exception | str) -> Record:
        message = str(error).strip() or "unknown Apple Calendar error"
        message = message[:2000]
        with self.database.transaction() as connection:
            connection.execute(
                """
                UPDATE events
                SET sync_status = 'failed', sync_error = ?
                WHERE id = ?
                """,
                (message, event_id),
            )
            return self._record(self._one(connection, "events", event_id))

    def _sync_created_event(self, event: Record) -> Record:
        if self.calendar_adapter is None:
            return self._event_sync_failed(
                event["id"],
                "Apple Calendar integration is disabled",
            )
        try:
            result = self.calendar_adapter.create_event(event)
        except Exception as exc:
            return self._event_sync_failed(event["id"], exc)
        return self._event_sync_succeeded(event["id"], result)

    def _sync_updated_event(self, event: Record) -> Record:
        if self.calendar_adapter is None:
            return self._event_sync_failed(
                event["id"],
                "Apple Calendar integration is disabled",
            )
        try:
            if event.get("external_id"):
                result = self.calendar_adapter.update_event(event)
            else:
                result = self.calendar_adapter.create_event(event)
        except Exception as exc:
            return self._event_sync_failed(event["id"], exc)
        return self._event_sync_succeeded(event["id"], result)

    def create_task(
        self,
        title: str,
        description: str | None = None,
        due_at: str | None = None,
        priority: str = "medium",
    ) -> Record:
        clean_title = required_text(title, "title", max_length=200)
        clean_description = optional_text(description, "description", max_length=4000)
        clean_due_at = optional_timestamp(due_at, "due_at")
        clean_priority = choice(priority, "priority", TASK_PRIORITIES)
        now = utc_now()
        provider = self.reminder_adapter.provider_name if self.reminder_adapter else "local"
        sync_status = "pending" if self.reminder_adapter else "local"

        with self.database.transaction() as connection:
            cursor = connection.execute(
                """
                INSERT INTO tasks
                    (title, description, status, priority, due_at, completed_at,
                     provider, sync_status, created_at, updated_at)
                VALUES (?, ?, 'pending', ?, ?, NULL, ?, ?, ?, ?)
                """,
                (
                    clean_title,
                    clean_description,
                    clean_priority,
                    clean_due_at,
                    provider,
                    sync_status,
                    now,
                    now,
                ),
            )
            task = self._record(self._one(connection, "tasks", int(cursor.lastrowid)))

        if self.reminder_adapter is not None:
            return self._sync_created_task(task)
        return task

    def list_tasks(
        self,
        status: str | None = None,
        priority: str | None = None,
        due_from: str | None = None,
        due_to: str | None = None,
        search: str | None = None,
        limit: int = 50,
    ) -> list[Record]:
        clauses: list[str] = []
        parameters: list[Any] = []

        if status is not None:
            clauses.append("status = ?")
            parameters.append(choice(status, "status", TASK_STATUSES))
        if priority is not None:
            clauses.append("priority = ?")
            parameters.append(choice(priority, "priority", TASK_PRIORITIES))
        if due_from is not None:
            clauses.append("due_at IS NOT NULL AND due_at >= ?")
            parameters.append(timestamp(due_from, "due_from"))
        if due_to is not None:
            clauses.append("due_at IS NOT NULL AND due_at <= ?")
            parameters.append(timestamp(due_to, "due_to"))
        if search is not None:
            clean_search = required_text(search, "search", max_length=200)
            clauses.append("(title LIKE ? OR COALESCE(description, '') LIKE ?)")
            pattern = f"%{clean_search}%"
            parameters.extend((pattern, pattern))

        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        parameters.append(result_limit(limit))
        query = f"""
            SELECT * FROM tasks
            {where}
            ORDER BY
                CASE status
                    WHEN 'in_progress' THEN 0
                    WHEN 'pending' THEN 1
                    WHEN 'completed' THEN 2
                    ELSE 3
                END,
                CASE WHEN due_at IS NULL THEN 1 ELSE 0 END,
                due_at ASC,
                created_at DESC
            LIMIT ?
        """

        with closing(self.database.connect()) as connection:
            rows = connection.execute(query, parameters).fetchall()
        return [self._record(row) for row in rows]

    def update_task(
        self,
        task_id: int,
        title: str | None = None,
        description: str | None = None,
        status: str | None = None,
        priority: str | None = None,
        due_at: str | None = None,
        clear_description: bool = False,
        clear_due_at: bool = False,
    ) -> Record:
        clean_id = positive_id(task_id, "task_id")
        updates: dict[str, Any] = {}

        if title is not None:
            updates["title"] = required_text(title, "title", max_length=200)
        if description is not None:
            updates["description"] = optional_text(description, "description", max_length=4000)
        elif clear_description:
            updates["description"] = None
        if priority is not None:
            updates["priority"] = choice(priority, "priority", TASK_PRIORITIES)
        if due_at is not None:
            updates["due_at"] = timestamp(due_at, "due_at")
        elif clear_due_at:
            updates["due_at"] = None
        if status is not None:
            clean_status = choice(status, "status", TASK_STATUSES)
            updates["status"] = clean_status
            updates["completed_at"] = utc_now() if clean_status == "completed" else None

        if not updates:
            raise TaskFlowError("provide at least one task field to update")
        updates["updated_at"] = utc_now()

        with self.database.transaction() as connection:
            current = self._record(self._one(connection, "tasks", clean_id))
            if current.get("provider") == "apple_reminders":
                updates["sync_status"] = "pending"
                updates["sync_error"] = None
            assignments = ", ".join(f"{column} = ?" for column in updates)
            connection.execute(
                f"UPDATE tasks SET {assignments} WHERE id = ?",
                (*updates.values(), clean_id),
            )
            updated = self._record(self._one(connection, "tasks", clean_id))

        if updated.get("provider") == "apple_reminders":
            return self._sync_updated_task(updated)
        return updated

    def delete_task(self, task_id: int) -> Record:
        clean_id = positive_id(task_id, "task_id")

        with closing(self.database.connect()) as connection:
            task = self._record(self._one(connection, "tasks", clean_id))

        if task.get("provider") == "apple_reminders" and task.get("external_id"):
            if self.reminder_adapter is None:
                failed = self._task_sync_failed(
                    clean_id,
                    "Apple Reminders integration is disabled; remote reminder was not deleted",
                )
                return {"deleted": False, "task": failed}
            try:
                self.reminder_adapter.delete_task(task)
            except Exception as exc:
                failed = self._task_sync_failed(clean_id, exc)
                return {"deleted": False, "task": failed}

        with self.database.transaction() as connection:
            connection.execute("DELETE FROM tasks WHERE id = ?", (clean_id,))
        return {"deleted": True, "task": task}

    def create_event(
        self,
        title: str,
        starts_at: str,
        ends_at: str,
        description: str | None = None,
        location: str | None = None,
        all_day: bool = False,
        alert_minutes_before: list[int] | None = None,
    ) -> Record:
        clean_title = required_text(title, "title", max_length=200)
        clean_starts_at = timestamp(starts_at, "starts_at")
        clean_ends_at = timestamp(ends_at, "ends_at")
        if clean_ends_at <= clean_starts_at:
            raise TaskFlowError("ends_at must be later than starts_at")
        clean_description = optional_text(description, "description", max_length=4000)
        clean_location = optional_text(location, "location", max_length=500)
        if not isinstance(all_day, bool):
            raise TaskFlowError("all_day must be true or false")
        clean_alerts = alert_minutes(alert_minutes_before)
        now = utc_now()
        provider = self.calendar_adapter.provider_name if self.calendar_adapter else "local"
        sync_status = "pending" if self.calendar_adapter else "local"

        with self.database.transaction() as connection:
            cursor = connection.execute(
                """
                INSERT INTO events
                    (title, description, location, starts_at, ends_at, all_day,
                     alert_minutes_before, provider, sync_status, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    clean_title,
                    clean_description,
                    clean_location,
                    clean_starts_at,
                    clean_ends_at,
                    int(all_day),
                    json.dumps(clean_alerts),
                    provider,
                    sync_status,
                    now,
                    now,
                ),
            )
            event = self._record(self._one(connection, "events", int(cursor.lastrowid)))

        if self.calendar_adapter is not None:
            return self._sync_created_event(event)
        return event

    def list_events(
        self,
        starts_from: str | None = None,
        starts_before: str | None = None,
        search: str | None = None,
        limit: int = 50,
    ) -> list[Record]:
        clauses: list[str] = []
        parameters: list[Any] = []

        # Return events that overlap the requested time window.
        if starts_from is not None:
            clauses.append("ends_at > ?")
            parameters.append(timestamp(starts_from, "starts_from"))
        if starts_before is not None:
            clauses.append("starts_at < ?")
            parameters.append(timestamp(starts_before, "starts_before"))
        if search is not None:
            clean_search = required_text(search, "search", max_length=200)
            clauses.append(
                "(title LIKE ? OR COALESCE(description, '') LIKE ? OR COALESCE(location, '') LIKE ?)"
            )
            pattern = f"%{clean_search}%"
            parameters.extend((pattern, pattern, pattern))

        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        parameters.append(result_limit(limit))
        query = f"""
            SELECT * FROM events
            {where}
            ORDER BY starts_at ASC, ends_at ASC
            LIMIT ?
        """

        with closing(self.database.connect()) as connection:
            rows = connection.execute(query, parameters).fetchall()
        return [self._record(row) for row in rows]

    def update_event(
        self,
        event_id: int,
        title: str | None = None,
        starts_at: str | None = None,
        ends_at: str | None = None,
        description: str | None = None,
        location: str | None = None,
        all_day: bool | None = None,
        alert_minutes_before: list[int] | None = None,
        clear_description: bool = False,
        clear_location: bool = False,
    ) -> Record:
        clean_id = positive_id(event_id, "event_id")
        updates: dict[str, Any] = {}

        if title is not None:
            updates["title"] = required_text(title, "title", max_length=200)
        if starts_at is not None:
            updates["starts_at"] = timestamp(starts_at, "starts_at")
        if ends_at is not None:
            updates["ends_at"] = timestamp(ends_at, "ends_at")
        if description is not None:
            updates["description"] = optional_text(description, "description", max_length=4000)
        elif clear_description:
            updates["description"] = None
        if location is not None:
            updates["location"] = optional_text(location, "location", max_length=500)
        elif clear_location:
            updates["location"] = None
        if all_day is not None:
            if not isinstance(all_day, bool):
                raise TaskFlowError("all_day must be true or false")
            updates["all_day"] = int(all_day)
        if alert_minutes_before is not None:
            updates["alert_minutes_before"] = json.dumps(
                alert_minutes(alert_minutes_before)
            )

        if not updates:
            raise TaskFlowError("provide at least one event field to update")

        with self.database.transaction() as connection:
            current = self._record(self._one(connection, "events", clean_id))
            final_start = updates.get("starts_at", current["starts_at"])
            final_end = updates.get("ends_at", current["ends_at"])
            if final_end <= final_start:
                raise TaskFlowError("ends_at must be later than starts_at")

            if current.get("provider") == "apple_calendar":
                updates["sync_status"] = "pending"
                updates["sync_error"] = None
            updates["updated_at"] = utc_now()
            assignments = ", ".join(f"{column} = ?" for column in updates)
            connection.execute(
                f"UPDATE events SET {assignments} WHERE id = ?",
                (*updates.values(), clean_id),
            )
            updated = self._record(self._one(connection, "events", clean_id))

        if updated.get("provider") == "apple_calendar":
            return self._sync_updated_event(updated)
        return updated

    def delete_event(self, event_id: int) -> Record:
        clean_id = positive_id(event_id, "event_id")

        with closing(self.database.connect()) as connection:
            event = self._record(self._one(connection, "events", clean_id))

        if event.get("provider") == "apple_calendar" and event.get("external_id"):
            if self.calendar_adapter is None:
                failed = self._event_sync_failed(
                    clean_id,
                    "Apple Calendar integration is disabled; remote event was not deleted",
                )
                return {"deleted": False, "event": failed}
            try:
                self.calendar_adapter.delete_event(event)
            except Exception as exc:
                failed = self._event_sync_failed(clean_id, exc)
                return {"deleted": False, "event": failed}

        with self.database.transaction() as connection:
            connection.execute("DELETE FROM events WHERE id = ?", (clean_id,))
        return {"deleted": True, "event": event}
