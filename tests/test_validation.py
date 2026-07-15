from __future__ import annotations

import pytest

from taskflow.validation import TaskFlowError, alert_minutes, timestamp


def test_timestamp_normalizes_to_utc() -> None:
    assert timestamp("2026-07-15T15:00:00-06:00", "starts_at") == "2026-07-15T21:00:00Z"


def test_timestamp_requires_timezone() -> None:
    with pytest.raises(TaskFlowError, match="timezone"):
        timestamp("2026-07-15T15:00:00", "starts_at")


def test_alert_minutes_normalizes_duplicates() -> None:
    assert alert_minutes([60, 15, 60, 0]) == [0, 15, 60]


@pytest.mark.parametrize("alerts", [[-1], [525_601], [15.5], [True]])
def test_alert_minutes_rejects_invalid_values(alerts) -> None:
    with pytest.raises(TaskFlowError, match="alert"):
        alert_minutes(alerts)
