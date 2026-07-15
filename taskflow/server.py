"""TaskFlow MCP tool definitions and stdio entry point."""

from __future__ import annotations

import os
from functools import lru_cache
from typing import Any

from mcp.server.fastmcp import FastMCP

from taskflow.database import Database
from taskflow.integrations.apple_calendar import AppleCalendarAdapter
from taskflow.integrations.apple_reminders import AppleRemindersAdapter
from taskflow.service import TaskFlowService


mcp = FastMCP(
    "TaskFlow",
    instructions=(
        "Manage personal tasks and scheduled events. Convert natural-language dates to "
        "timezone-aware ISO 8601 timestamps before calling tools. TaskFlow owns validation "
        "and persistence; it does not manage journal entries."
    ),
)


@lru_cache(maxsize=1)
def get_service() -> TaskFlowService:
    calendar_enabled = os.environ.get(
        "TASKFLOW_APPLE_CALENDAR_ENABLED", "false"
    ).strip().lower()
    if calendar_enabled in {"1", "true", "yes", "on"}:
        calendar_name = os.environ.get("TASKFLOW_APPLE_CALENDAR_NAME", "TaskFlow")
        calendar_adapter = AppleCalendarAdapter(calendar_name)
    elif calendar_enabled in {"", "0", "false", "no", "off"}:
        calendar_adapter = None
    else:
        raise ValueError("TASKFLOW_APPLE_CALENDAR_ENABLED must be true or false")

    reminders_enabled = os.environ.get(
        "TASKFLOW_APPLE_REMINDERS_ENABLED", "false"
    ).strip().lower()
    if reminders_enabled in {"1", "true", "yes", "on"}:
        list_name = os.environ.get("TASKFLOW_APPLE_REMINDERS_LIST_NAME", "TaskFlow")
        reminder_adapter = AppleRemindersAdapter(list_name)
    elif reminders_enabled in {"", "0", "false", "no", "off"}:
        reminder_adapter = None
    else:
        raise ValueError("TASKFLOW_APPLE_REMINDERS_ENABLED must be true or false")

    return TaskFlowService(
        Database(),
        calendar_adapter=calendar_adapter,
        reminder_adapter=reminder_adapter,
    )


@mcp.tool()
def create_task(
    title: str,
    description: str | None = None,
    due_at: str | None = None,
    priority: str = "medium",
) -> dict[str, Any]:
    """Create a task. due_at must be a timezone-aware ISO 8601 timestamp when provided."""
    return get_service().create_task(title, description, due_at, priority)


@mcp.tool()
def list_tasks(
    status: str | None = None,
    priority: str | None = None,
    due_from: str | None = None,
    due_to: str | None = None,
    search: str | None = None,
    limit: int = 50,
) -> list[dict[str, Any]]:
    """List tasks, optionally filtering by status, priority, due-time range, or text."""
    return get_service().list_tasks(status, priority, due_from, due_to, search, limit)


@mcp.tool()
def update_task(
    task_id: int,
    title: str | None = None,
    description: str | None = None,
    status: str | None = None,
    priority: str | None = None,
    due_at: str | None = None,
    clear_description: bool = False,
    clear_due_at: bool = False,
) -> dict[str, Any]:
    """Update selected task fields. Statuses: pending, in_progress, completed, cancelled."""
    return get_service().update_task(
        task_id,
        title,
        description,
        status,
        priority,
        due_at,
        clear_description,
        clear_due_at,
    )


@mcp.tool()
def delete_task(task_id: int) -> dict[str, Any]:
    """Permanently delete a task by ID and return the deleted record."""
    return get_service().delete_task(task_id)


@mcp.tool()
def create_event(
    title: str,
    starts_at: str,
    ends_at: str,
    description: str | None = None,
    location: str | None = None,
    all_day: bool = False,
    alert_minutes_before: list[int] | None = None,
) -> dict[str, Any]:
    """Create an event. Alerts are whole minutes before start, such as [15, 60]."""
    return get_service().create_event(
        title,
        starts_at,
        ends_at,
        description,
        location,
        all_day,
        alert_minutes_before,
    )


@mcp.tool()
def list_events(
    starts_from: str | None = None,
    starts_before: str | None = None,
    search: str | None = None,
    limit: int = 50,
) -> list[dict[str, Any]]:
    """List events that overlap an optional time window, ordered by start time."""
    return get_service().list_events(starts_from, starts_before, search, limit)


@mcp.tool()
def update_event(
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
) -> dict[str, Any]:
    """Update selected event fields while preserving a valid start/end time range."""
    return get_service().update_event(
        event_id,
        title,
        starts_at,
        ends_at,
        description,
        location,
        all_day,
        alert_minutes_before,
        clear_description,
        clear_location,
    )


@mcp.tool()
def delete_event(event_id: int) -> dict[str, Any]:
    """Permanently delete an event by ID and return the deleted record."""
    return get_service().delete_event(event_id)


def main() -> None:
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
