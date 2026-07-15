"""Validation and normalization helpers for TaskFlow."""

from __future__ import annotations

from datetime import UTC, datetime


TASK_STATUSES = ("pending", "in_progress", "completed", "cancelled")
TASK_PRIORITIES = ("low", "medium", "high")


class TaskFlowError(ValueError):
    """A user-correctable TaskFlow validation or lookup error."""


def required_text(value: str, field: str, *, max_length: int) -> str:
    if not isinstance(value, str):
        raise TaskFlowError(f"{field} must be text")
    normalized = value.strip()
    if not normalized:
        raise TaskFlowError(f"{field} is required")
    if len(normalized) > max_length:
        raise TaskFlowError(f"{field} must be {max_length} characters or fewer")
    return normalized


def optional_text(value: str | None, field: str, *, max_length: int) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise TaskFlowError(f"{field} must be text")
    normalized = value.strip()
    if not normalized:
        return None
    if len(normalized) > max_length:
        raise TaskFlowError(f"{field} must be {max_length} characters or fewer")
    return normalized


def choice(value: str, field: str, allowed: tuple[str, ...]) -> str:
    normalized = required_text(value, field, max_length=50).lower()
    if normalized not in allowed:
        options = ", ".join(allowed)
        raise TaskFlowError(f"{field} must be one of: {options}")
    return normalized


def positive_id(value: int, field: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise TaskFlowError(f"{field} must be a positive integer")
    return value


def result_limit(value: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= 200:
        raise TaskFlowError("limit must be between 1 and 200")
    return value


def alert_minutes(value: list[int] | None) -> list[int]:
    """Validate relative event alerts expressed as minutes before the start."""
    if value is None:
        return []
    if not isinstance(value, list):
        raise TaskFlowError("alert_minutes_before must be a list of whole minutes")
    if len(value) > 10:
        raise TaskFlowError("an event can have at most 10 alerts")

    normalized: set[int] = set()
    for minutes in value:
        if isinstance(minutes, bool) or not isinstance(minutes, int):
            raise TaskFlowError("each alert must be a whole number of minutes")
        if not 0 <= minutes <= 525_600:
            raise TaskFlowError("each alert must be between 0 and 525600 minutes before the event")
        normalized.add(minutes)

    return sorted(normalized)


def timestamp(value: str, field: str) -> str:
    """Normalize an offset-aware ISO 8601 timestamp to UTC."""
    normalized = required_text(value, field, max_length=64)
    candidate = normalized[:-1] + "+00:00" if normalized.endswith(("Z", "z")) else normalized

    try:
        parsed = datetime.fromisoformat(candidate)
    except ValueError as exc:
        raise TaskFlowError(
            f"{field} must be an ISO 8601 timestamp, for example 2026-07-15T15:00:00-06:00"
        ) from exc

    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise TaskFlowError(f"{field} must include a timezone offset or Z")

    return parsed.astimezone(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def optional_timestamp(value: str | None, field: str) -> str | None:
    return None if value is None else timestamp(value, field)


def utc_now() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")
