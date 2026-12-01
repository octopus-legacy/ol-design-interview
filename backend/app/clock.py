"""The one place the app gets the time from.

Call it as `clock.now()`, never `from app.clock import now`, so that a test can
replace it with `monkeypatch.setattr(clock, "now", ...)`.
"""

from __future__ import annotations

import os
from contextlib import suppress
from datetime import UTC, datetime, timedelta


def now() -> datetime:
    """The real clock, in UTC."""
    return datetime.now(UTC)


def timestamp(moment: datetime) -> str:
    """An ISO 8601 string in UTC with milliseconds, such as 2026-03-04T09:30:05.123Z.

    Every timestamp has this exact form, so they sort as text in time order, and
    it is the form JavaScript's Date reads and writes.
    """
    return moment.astimezone(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def after_delay(moment: datetime, setting: str, default: str) -> datetime:
    """The time one delay after this moment.

    The delay is a number of seconds in the environment variable named by setting.
    It is read on every call, so a change is used from the next call on.
    """
    seconds = os.environ.get(setting) or default
    # Text that is not a number, or a number too large to add to a date.
    with suppress(ValueError, OverflowError):
        delay = timedelta(seconds=float(seconds))
        if delay >= timedelta(0):
            return moment + delay
    raise RuntimeError(
        f"{setting} has to be a number of seconds, zero or more. It is set to {seconds!r}."
    )
