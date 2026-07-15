"""Outbound-only Apple Reminders integration using macOS JXA automation."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any, Callable, Mapping

from taskflow.integrations.base import ReminderSyncResult


class AppleRemindersError(RuntimeError):
    """Raised when macOS Reminders automation cannot complete an operation."""


Runner = Callable[..., subprocess.CompletedProcess[str]]


class AppleRemindersAdapter:
    provider_name = "apple_reminders"

    def __init__(
        self,
        list_name: str,
        *,
        runner: Runner = subprocess.run,
        script_path: str | Path | None = None,
        timeout: int = 30,
    ) -> None:
        normalized_name = list_name.strip()
        if not normalized_name:
            raise ValueError("list_name is required")
        self.list_name = normalized_name
        self.runner = runner
        self.script_path = (
            Path(script_path)
            if script_path is not None
            else Path(__file__).with_name("apple_reminders.js")
        )
        self.timeout = timeout

    def create_task(self, task: Mapping[str, Any]) -> ReminderSyncResult:
        response = self._run("create", self._task_payload(task))
        return self._sync_result(response)

    def update_task(self, task: Mapping[str, Any]) -> ReminderSyncResult:
        external_id = task.get("external_id")
        if not external_id:
            raise AppleRemindersError("task does not have an Apple Reminders identifier")
        payload = self._task_payload(task)
        payload["external_id"] = external_id
        response = self._run("update", payload)
        return self._sync_result(response)

    def delete_task(self, task: Mapping[str, Any]) -> None:
        external_id = task.get("external_id")
        if not isinstance(external_id, str) or not external_id.strip():
            raise AppleRemindersError("task does not have an Apple Reminders identifier")
        self._run(
            "delete",
            {
                "list_name": self.list_name,
                "external_id": external_id,
                "taskflow_marker": self._taskflow_marker(task),
            },
        )

    def _task_payload(self, task: Mapping[str, Any]) -> dict[str, Any]:
        return {
            "list_name": self.list_name,
            "title": task["title"],
            "description": task.get("description") or "",
            "due_at": task.get("due_at"),
            "priority": task["priority"],
            "completed": task["status"] in {"completed", "cancelled"},
            "taskflow_marker": self._taskflow_marker(task),
        }

    @staticmethod
    def _taskflow_marker(task: Mapping[str, Any]) -> str:
        return f"[TaskFlow task {task['id']}]"

    def _sync_result(self, response: Mapping[str, Any]) -> ReminderSyncResult:
        external_id = response.get("external_id")
        list_name = response.get("list_name")
        if not isinstance(external_id, str) or not external_id:
            raise AppleRemindersError("Reminders did not return an identifier")
        if not isinstance(list_name, str) or not list_name:
            list_name = self.list_name
        return ReminderSyncResult(external_id, list_name)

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
            raise AppleRemindersError(f"could not run Reminders automation: {exc}") from exc

        if completed.returncode != 0:
            detail = completed.stderr.strip() or completed.stdout.strip() or "unknown error"
            raise AppleRemindersError(f"Reminders automation failed: {detail}")

        try:
            response = json.loads(completed.stdout.strip())
        except json.JSONDecodeError as exc:
            raise AppleRemindersError("Reminders automation returned an invalid response") from exc

        if not isinstance(response, dict):
            raise AppleRemindersError("Reminders automation returned an invalid response")
        if not response.get("ok"):
            detail = response.get("error") or "unknown Reminders error"
            raise AppleRemindersError(str(detail))
        return response

