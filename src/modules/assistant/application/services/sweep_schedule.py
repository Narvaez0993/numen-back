"""When each person's Corte and weekly review are due, on THEIR clock.

The sweeps run every hour for everyone. A person is composed in the hours right
after their own month or week closes — 1:00 a.m. on the 1st, 2:00 a.m. on Monday,
wherever they are — instead of at one UTC instant that was only right for Bogotá.

Two ways to ask:

- the hourly run looks at a short window after the trigger (`WINDOW_HOURS`), so a
  zone that skips or repeats that hour on a daylight-saving night, or a worker that
  was down for an hour, still gets its output the same morning;
- the catch-up run (worker start, and once a day) takes anyone whose trigger has
  already passed, which is the backfill after a deploy or an outage.

Neither can write twice: one output per user, kind and period is a unique index.
"""

from datetime import datetime
from typing import Final

from src.modules.assistant.domain.periods import previous_iso_week, previous_month
from src.shared.domain.timezones import local_now

MONTHLY_HOUR: Final[int] = 1
"""1:00 a.m. on the 1st — what 06:00 UTC always was in Bogotá."""
WEEKLY_HOUR: Final[int] = 2
"""2:00 a.m. on Monday — what 07:00 UTC always was in Bogotá."""
WINDOW_HOURS: Final[int] = 3
MONDAY: Final[int] = 0


def _in_window(hour: int, trigger: int, *, catch_up: bool) -> bool:
    if hour < trigger:
        return False
    return catch_up or hour < trigger + WINDOW_HOURS


def monthly_period_due(now: datetime, timezone: str, *, catch_up: bool = False) -> str | None:
    """The month (`YYYY-MM`) whose Corte this person should get now, or `None`.

    The hourly run answers only on the 1st, inside the window. The catch-up run
    answers on any day — except in the first hour of the 1st, before the trigger."""
    local = local_now(now, timezone)
    if local.day == 1:
        if not _in_window(local.hour, MONTHLY_HOUR, catch_up=catch_up):
            return None
    elif not catch_up:
        return None
    return previous_month(local.date().isoformat())


def weekly_period_due(now: datetime, timezone: str, *, catch_up: bool = False) -> str | None:
    """The ISO week (`YYYY-Www`) whose review this person should get now, or `None`."""
    local = local_now(now, timezone)
    if local.weekday() == MONDAY:
        if not _in_window(local.hour, WEEKLY_HOUR, catch_up=catch_up):
            return None
    elif not catch_up:
        return None
    return previous_iso_week(local.date().isoformat())
