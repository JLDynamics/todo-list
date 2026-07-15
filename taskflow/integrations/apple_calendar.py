"""Outbound-only Apple Calendar integration using macOS JXA automation."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any, Callable, Mapping

from taskflow.integrations.base import CalendarSyncResult


class AppleCalendarError(RuntimeError):
    """Raised when macOS Calendar automation cannot complete an operation."""


Runner = Callable[..., subprocess.CompletedProcess[str]]


class AppleCalendarAdapter:
    provider_name = "apple_calendar"

    def __init__(
        self,
        calendar_name: str,
        *,
        runner: Runner = subprocess.run,
        script_path: str | Path | None = None,
        timeout: int = 30,
    ) -> None:
        normalized_name = calendar_name.strip()
        if not normalized_name:
            raise ValueError("calendar_name is required")
        self.calendar_name = normalized_name
        self.runner = runner
        self.script_path = (
            Path(script_path)
            if script_path is not None
            else Path(__file__).with_name("apple_calendar.js")
        )
        self.timeout = timeout

    def create_event(self, event: Mapping[str, Any]) -> CalendarSyncResult:
        response = self._run("create", self._event_payload(event))
        return self._sync_result(response)

    def update_event(self, event: Mapping[str, Any]) -> CalendarSyncResult:
        external_id = event.get("external_id")
        if not external_id:
            raise AppleCalendarError("event does not have an Apple Calendar identifier")
        payload = self._event_payload(event)
        payload["external_id"] = external_id
        response = self._run("update", payload)
        return self._sync_result(response)

    def delete_event(self, event: Mapping[str, Any]) -> None:
        external_id = event.get("external_id")
        if not isinstance(external_id, str):
            raise AppleCalendarError("event does not have an Apple Calendar identifier")
        if not external_id.strip():
            raise AppleCalendarError("external_id is required")
        self._run(
            "delete",
            {
                "calendar_name": self.calendar_name,
                "external_id": external_id,
                "taskflow_url": self._taskflow_url(event),
            },
        )

    def _event_payload(self, event: Mapping[str, Any]) -> dict[str, Any]:
        return {
            "calendar_name": self.calendar_name,
            "title": event["title"],
            "description": event.get("description") or "",
            "location": event.get("location") or "",
            "starts_at": event["starts_at"],
            "ends_at": event["ends_at"],
            "all_day": bool(event.get("all_day", False)),
            "alert_minutes_before": list(event.get("alert_minutes_before") or []),
            "taskflow_url": self._taskflow_url(event),
        }

    @staticmethod
    def _taskflow_url(event: Mapping[str, Any]) -> str:
        return f"taskflow://event/{event['id']}"

    def _sync_result(self, response: Mapping[str, Any]) -> CalendarSyncResult:
        external_id = response.get("external_id")
        calendar_name = response.get("calendar_name")
        if not isinstance(external_id, str) or not external_id:
            raise AppleCalendarError("Calendar did not return an event identifier")
        if not isinstance(calendar_name, str) or not calendar_name:
            calendar_name = self.calendar_name
        return CalendarSyncResult(external_id, calendar_name)

    def _run(self, action: str, payload: Mapping[str, Any]) -> dict[str, Any]:
        command = [
            "/usr/bin/osascript",
            "-l",
            "JavaScript",
            str(self.script_path),
            action,
            json.dumps(payload, separators=(",", ":")),
        ]

        try:
            completed = self.runner(
                command,
                capture_output=True,
                text=True,
                timeout=self.timeout,
                check=False,
            )
        except (OSError, subprocess.SubprocessError) as exc:
            raise AppleCalendarError(f"could not run Calendar automation: {exc}") from exc

        if completed.returncode != 0:
            detail = completed.stderr.strip() or completed.stdout.strip() or "unknown error"
            raise AppleCalendarError(f"Calendar automation failed: {detail}")

        try:
            response = json.loads(completed.stdout.strip())
        except json.JSONDecodeError as exc:
            raise AppleCalendarError("Calendar automation returned an invalid response") from exc

        if not isinstance(response, dict):
            raise AppleCalendarError("Calendar automation returned an invalid response")
        if not response.get("ok"):
            detail = response.get("error") or "unknown Calendar error"
            raise AppleCalendarError(str(detail))
        return response
