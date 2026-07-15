"""Interfaces shared by optional calendar integrations."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping, Protocol


@dataclass(frozen=True)
class CalendarSyncResult:
    external_id: str
    calendar_name: str


@dataclass(frozen=True)
class ReminderSyncResult:
    external_id: str
    list_name: str


class CalendarAdapter(Protocol):
    provider_name: str

    def create_event(self, event: Mapping[str, Any]) -> CalendarSyncResult: ...

    def update_event(self, event: Mapping[str, Any]) -> CalendarSyncResult: ...

    def delete_event(self, event: Mapping[str, Any]) -> None: ...


class ReminderAdapter(Protocol):
    provider_name: str

    def create_task(self, task: Mapping[str, Any]) -> ReminderSyncResult: ...

    def update_task(self, task: Mapping[str, Any]) -> ReminderSyncResult: ...

    def delete_task(self, task: Mapping[str, Any]) -> None: ...
