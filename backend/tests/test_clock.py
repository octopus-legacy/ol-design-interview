"""All time comes from clock.now(). Timestamps are ISO 8601 strings in UTC."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from app import clock


def test_now_is_the_real_clock_in_utc() -> None:
    before = datetime.now(UTC)
    moment = clock.now()
    after = datetime.now(UTC)

    assert moment.utcoffset() == timedelta(0)
    assert before <= moment <= after


def test_a_test_can_replace_the_clock(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(clock, "now", lambda: datetime(2031, 1, 2, 3, 4, 5, tzinfo=UTC))

    started = client.post("/api/applications").json()

    assert started["created_at"] == "2031-01-02T03:04:05.000Z"
    assert started["updated_at"] == "2031-01-02T03:04:05.000Z"


def test_a_timestamp_is_iso_8601_in_utc() -> None:
    moment = datetime(2026, 3, 4, 9, 30, 5, 123456, tzinfo=UTC)

    assert clock.timestamp(moment) == "2026-03-04T09:30:05.123Z"


def test_a_timestamp_from_another_offset_is_converted_to_utc() -> None:
    moment = datetime(2026, 7, 1, 10, 0, tzinfo=timezone(timedelta(hours=1)))

    assert clock.timestamp(moment) == "2026-07-01T09:00:00.000Z"


def test_timestamps_sort_as_text_in_time_order() -> None:
    earlier = datetime(2026, 3, 4, 9, 30, 5, 999000, tzinfo=UTC)
    later = earlier + timedelta(milliseconds=1)

    assert clock.timestamp(earlier) < clock.timestamp(later)
