"""Optional external service adapters for TaskFlow."""

from taskflow.integrations.base import (
    CalendarAdapter,
    CalendarSyncResult,
    ReminderAdapter,
    ReminderSyncResult,
)

__all__ = [
    "CalendarAdapter",
    "CalendarSyncResult",
    "ReminderAdapter",
    "ReminderSyncResult",
]
