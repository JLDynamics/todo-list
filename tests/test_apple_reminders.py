from __future__ import annotations

import json
import subprocess

import pytest

from taskflow.integrations.apple_reminders import (
    AppleRemindersAdapter,
    AppleRemindersError,
)


def sample_task() -> dict[str, object]:
    return {
        "id": 12,
        "title": "Submit expenses",
        "description": "Include July receipts",
        "status": "pending",
        "priority": "high",
        "due_at": "2026-07-20T22:00:00Z",
    }


def test_create_task_calls_jxa_with_mapped_payload() -> None:
    captured: list[str] = []

    def runner(command, **kwargs):
        captured.extend(command)
        return subprocess.CompletedProcess(
            command,
            0,
            stdout=json.dumps(
                {
                    "ok": True,
                    "external_id": "reminder-id-1",
                    "list_name": "TaskFlow",
                }
            ),
            stderr="",
        )

    adapter = AppleRemindersAdapter("TaskFlow", runner=runner)
    result = adapter.create_task(sample_task())

    assert captured[:3] == ["/usr/bin/osascript", "-l", "JavaScript"]
    assert captured[-2] == "create"
    payload = json.loads(captured[-1])
    assert payload["priority"] == "high"
    assert payload["due_at"] == "2026-07-20T22:00:00Z"
    assert payload["taskflow_marker"] == "[TaskFlow task 12]"
    assert result.external_id == "reminder-id-1"


def test_cancelled_task_maps_to_checked_reminder() -> None:
    captured: list[str] = []

    def runner(command, **kwargs):
        captured.extend(command)
        return subprocess.CompletedProcess(
            command,
            0,
            stdout=json.dumps(
                {
                    "ok": True,
                    "external_id": "reminder-id-1",
                    "list_name": "TaskFlow",
                }
            ),
            stderr="",
        )

    task = sample_task()
    task["status"] = "cancelled"
    AppleRemindersAdapter("TaskFlow", runner=runner).create_task(task)

    assert json.loads(captured[-1])["completed"] is True


def test_adapter_surfaces_reminders_error() -> None:
    def runner(command, **kwargs):
        return subprocess.CompletedProcess(
            command,
            0,
            stdout=json.dumps({"ok": False, "error": "Reminders list was not found"}),
            stderr="",
        )

    adapter = AppleRemindersAdapter("TaskFlow", runner=runner)

    with pytest.raises(AppleRemindersError, match="was not found"):
        adapter.create_task(sample_task())


def test_delete_task_passes_identifier_and_marker() -> None:
    captured: list[str] = []

    def runner(command, **kwargs):
        captured.extend(command)
        return subprocess.CompletedProcess(
            command,
            0,
            stdout=json.dumps({"ok": True, "deleted": True}),
            stderr="",
        )

    task = sample_task()
    task["external_id"] = "reminder-id-1"
    AppleRemindersAdapter("TaskFlow", runner=runner).delete_task(task)

    payload = json.loads(captured[-1])
    assert payload["external_id"] == "reminder-id-1"
    assert payload["taskflow_marker"] == "[TaskFlow task 12]"

