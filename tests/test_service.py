from __future__ import annotations

from pathlib import Path

import pytest

from taskflow.database import Database
from taskflow.integrations.base import CalendarSyncResult, ReminderSyncResult
from taskflow.service import TaskFlowService
from taskflow.validation import TaskFlowError


@pytest.fixture
def service(tmp_path: Path) -> TaskFlowService:
    return TaskFlowService(Database(tmp_path / "taskflow.db"))


def test_task_lifecycle(service: TaskFlowService) -> None:
    created = service.create_task(
        "Submit expense report",
        "Include July receipts",
        "2026-07-16T17:00:00-06:00",
        "high",
    )

    assert created["status"] == "pending"
    assert created["due_at"] == "2026-07-16T23:00:00Z"
    assert service.list_tasks(priority="high") == [created]

    completed = service.update_task(created["id"], status="completed", clear_description=True)
    assert completed["status"] == "completed"
    assert completed["description"] is None
    assert completed["completed_at"] is not None

    result = service.delete_task(created["id"])
    assert result["deleted"] is True
    assert service.list_tasks() == []


def test_task_filters_by_due_range(service: TaskFlowService) -> None:
    service.create_task("Soon", due_at="2026-07-15T09:00:00Z")
    service.create_task("Later", due_at="2026-08-01T09:00:00Z")
    service.create_task("No deadline")

    tasks = service.list_tasks(
        due_from="2026-07-15T00:00:00Z",
        due_to="2026-07-31T23:59:59Z",
    )
    assert [task["title"] for task in tasks] == ["Soon"]


def test_event_lifecycle_and_overlap_filter(service: TaskFlowService) -> None:
    created = service.create_event(
        "Project review",
        "2026-07-15T10:00:00-06:00",
        "2026-07-15T11:00:00-06:00",
        location="Office",
    )

    events = service.list_events(
        starts_from="2026-07-15T16:30:00Z",
        starts_before="2026-07-15T18:00:00Z",
    )
    assert [event["id"] for event in events] == [created["id"]]

    updated = service.update_event(created["id"], location="Video call", all_day=False)
    assert updated["location"] == "Video call"

    result = service.delete_event(created["id"])
    assert result["event"]["title"] == "Project review"


def test_event_rejects_invalid_time_range(service: TaskFlowService) -> None:
    with pytest.raises(TaskFlowError, match="later"):
        service.create_event(
            "Invalid event",
            "2026-07-15T11:00:00Z",
            "2026-07-15T10:00:00Z",
        )


def test_missing_record_returns_clear_error(service: TaskFlowService) -> None:
    with pytest.raises(TaskFlowError, match="task 999 was not found"):
        service.delete_task(999)


class FakeCalendarAdapter:
    provider_name = "apple_calendar"

    def __init__(self) -> None:
        self.created: list[dict] = []
        self.updated: list[dict] = []
        self.deleted: list[str] = []
        self.fail_create = False
        self.fail_delete = False

    def create_event(self, event):
        if self.fail_create:
            raise RuntimeError("Calendar permission denied")
        self.created.append(dict(event))
        return CalendarSyncResult("apple-uid-1", "TaskFlow")

    def update_event(self, event):
        self.updated.append(dict(event))
        return CalendarSyncResult(event["external_id"], "TaskFlow")

    def delete_event(self, event):
        if self.fail_delete:
            raise RuntimeError("Calendar is unavailable")
        self.deleted.append(event["external_id"])


def test_event_syncs_outbound_to_calendar(tmp_path: Path) -> None:
    adapter = FakeCalendarAdapter()
    service = TaskFlowService(Database(tmp_path / "synced.db"), adapter)

    created = service.create_event(
        "Synced meeting",
        "2026-07-20T10:00:00-06:00",
        "2026-07-20T11:00:00-06:00",
        alert_minutes_before=[60, 15, 60],
    )
    assert created["provider"] == "apple_calendar"
    assert created["sync_status"] == "synced"
    assert created["external_id"] == "apple-uid-1"
    assert created["alert_minutes_before"] == [15, 60]
    assert adapter.created[-1]["alert_minutes_before"] == [15, 60]

    updated = service.update_event(
        created["id"],
        location="Office",
        alert_minutes_before=[],
    )
    assert updated["sync_status"] == "synced"
    assert updated["alert_minutes_before"] == []
    assert adapter.updated[-1]["location"] == "Office"
    assert adapter.updated[-1]["alert_minutes_before"] == []

    result = service.delete_event(created["id"])
    assert result["deleted"] is True
    assert adapter.deleted == ["apple-uid-1"]


def test_create_sync_failure_preserves_local_event(tmp_path: Path) -> None:
    adapter = FakeCalendarAdapter()
    adapter.fail_create = True
    service = TaskFlowService(Database(tmp_path / "failed-create.db"), adapter)

    created = service.create_event(
        "Keep me locally",
        "2026-07-20T10:00:00Z",
        "2026-07-20T11:00:00Z",
    )

    assert created["sync_status"] == "failed"
    assert "permission denied" in created["sync_error"]
    assert service.list_events()[0]["id"] == created["id"]


class FakeReminderAdapter:
    provider_name = "apple_reminders"

    def __init__(self) -> None:
        self.created: list[dict] = []
        self.updated: list[dict] = []
        self.deleted: list[str] = []
        self.fail_create = False
        self.fail_delete = False

    def create_task(self, task):
        if self.fail_create:
            raise RuntimeError("Reminders permission denied")
        self.created.append(dict(task))
        return ReminderSyncResult("reminder-id-1", "TaskFlow")

    def update_task(self, task):
        self.updated.append(dict(task))
        return ReminderSyncResult(task["external_id"], "TaskFlow")

    def delete_task(self, task):
        if self.fail_delete:
            raise RuntimeError("Reminders is unavailable")
        self.deleted.append(task["external_id"])


def test_task_syncs_outbound_to_reminders(tmp_path: Path) -> None:
    adapter = FakeReminderAdapter()
    service = TaskFlowService(
        Database(tmp_path / "synced-task.db"),
        reminder_adapter=adapter,
    )

    created = service.create_task(
        "Submit expenses",
        due_at="2026-07-20T16:00:00-06:00",
        priority="high",
    )
    assert created["provider"] == "apple_reminders"
    assert created["sync_status"] == "synced"
    assert created["external_id"] == "reminder-id-1"
    assert adapter.created[-1]["priority"] == "high"

    completed = service.update_task(created["id"], status="completed")
    assert completed["sync_status"] == "synced"
    assert adapter.updated[-1]["status"] == "completed"

    result = service.delete_task(created["id"])
    assert result["deleted"] is True
    assert adapter.deleted == ["reminder-id-1"]


def test_task_sync_failure_preserves_local_task(tmp_path: Path) -> None:
    adapter = FakeReminderAdapter()
    adapter.fail_create = True
    service = TaskFlowService(
        Database(tmp_path / "failed-task-create.db"),
        reminder_adapter=adapter,
    )

    created = service.create_task("Keep this task locally")

    assert created["sync_status"] == "failed"
    assert "permission denied" in created["sync_error"]
    assert service.list_tasks()[0]["id"] == created["id"]


def test_task_delete_failure_preserves_both_records(tmp_path: Path) -> None:
    adapter = FakeReminderAdapter()
    service = TaskFlowService(
        Database(tmp_path / "failed-task-delete.db"),
        reminder_adapter=adapter,
    )
    created = service.create_task("Do not lose this task")
    adapter.fail_delete = True

    result = service.delete_task(created["id"])

    assert result["deleted"] is False
    assert result["task"]["sync_status"] == "failed"
    assert service.list_tasks()[0]["id"] == created["id"]


def test_delete_sync_failure_preserves_both_records(tmp_path: Path) -> None:
    adapter = FakeCalendarAdapter()
    service = TaskFlowService(Database(tmp_path / "failed-delete.db"), adapter)
    created = service.create_event(
        "Do not lose me",
        "2026-07-20T10:00:00Z",
        "2026-07-20T11:00:00Z",
    )
    adapter.fail_delete = True

    result = service.delete_event(created["id"])

    assert result["deleted"] is False
    assert result["event"]["sync_status"] == "failed"
    assert service.list_events()[0]["id"] == created["id"]
