from __future__ import annotations

import json
import subprocess

import pytest

from taskflow.integrations.apple_calendar import AppleCalendarAdapter, AppleCalendarError


def sample_event() -> dict[str, object]:
    return {
        "id": 7,
        "title": "Calendar prototype test",
        "description": "Created by TaskFlow",
        "location": "Calgary",
        "starts_at": "2026-07-20T16:00:00Z",
        "ends_at": "2026-07-20T17:00:00Z",
        "all_day": False,
        "alert_minutes_before": [15, 60],
    }


def test_create_event_calls_jxa_with_json_payload() -> None:
    captured: dict[str, object] = {}

    def runner(command, **kwargs):
        captured["command"] = command
        captured["kwargs"] = kwargs
        return subprocess.CompletedProcess(
            command,
            0,
            stdout=json.dumps(
                {
                    "ok": True,
                    "external_id": "apple-uid-1",
                    "calendar_name": "TaskFlow",
                }
            ),
            stderr="",
        )

    adapter = AppleCalendarAdapter("TaskFlow", runner=runner)
    result = adapter.create_event(sample_event())

    command = captured["command"]
    assert command[:3] == ["/usr/bin/osascript", "-l", "JavaScript"]
    assert command[-2] == "create"
    assert json.loads(command[-1])["title"] == "Calendar prototype test"
    assert json.loads(command[-1])["alert_minutes_before"] == [15, 60]
    assert result.external_id == "apple-uid-1"


def test_adapter_surfaces_calendar_error() -> None:
    def runner(command, **kwargs):
        return subprocess.CompletedProcess(
            command,
            0,
            stdout=json.dumps({"ok": False, "error": "Calendar 'TaskFlow' was not found"}),
            stderr="",
        )

    adapter = AppleCalendarAdapter("TaskFlow", runner=runner)

    with pytest.raises(AppleCalendarError, match="was not found"):
        adapter.create_event(sample_event())


def test_delete_event_passes_external_identifier() -> None:
    captured: list[str] = []

    def runner(command, **kwargs):
        captured.extend(command)
        return subprocess.CompletedProcess(
            command,
            0,
            stdout=json.dumps({"ok": True, "deleted": True}),
            stderr="",
        )

    adapter = AppleCalendarAdapter("TaskFlow", runner=runner)
    event = sample_event()
    event["external_id"] = "apple-uid-1"
    adapter.delete_event(event)

    assert captured[-2] == "delete"
    assert json.loads(captured[-1])["external_id"] == "apple-uid-1"
    assert json.loads(captured[-1])["taskflow_url"] == "taskflow://event/7"
