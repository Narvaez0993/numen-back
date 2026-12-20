"""The one place that knows what day and hour it is *for a person*.

A user carries an IANA zone name ("America/Bogota"). Everything that depends on
their calendar — today when the client does not say, when a charge opens, which
month a summary closes, the hour of a reminder — goes through here, so daylight
saving never shifts anything and no module does its own arithmetic with offsets.
"""

from datetime import UTC, date, datetime, timedelta, timezone, tzinfo
from functools import lru_cache
from typing import Final
from zoneinfo import ZoneInfo, available_timezones

DEFAULT_TIMEZONE: Final[str] = "America/Bogota"
"""Where a user is taken to be until their app says otherwise (the product's home)."""

_DEFAULT_FALLBACK: Final[tzinfo] = timezone(timedelta(hours=-5), DEFAULT_TIMEZONE)
"""Bogotá has no daylight saving, so a fixed offset is exact. Only used when the
host has no zone database at all."""


@lru_cache(maxsize=1)
def _known_zones() -> frozenset[str]:
    return frozenset(available_timezones())


def is_valid_timezone(name: str) -> bool:
    """A real IANA zone, spelled canonically ("america/bogota" is refused: it would
    resolve on one operating system and not on another)."""
    return name in _known_zones()


@lru_cache(maxsize=512)
def _zone(name: str) -> tzinfo:
    if is_valid_timezone(name):
        return ZoneInfo(name)
    if name != DEFAULT_TIMEZONE and is_valid_timezone(DEFAULT_TIMEZONE):
        return ZoneInfo(DEFAULT_TIMEZONE)
    return _DEFAULT_FALLBACK


def local_now(now: datetime, timezone_name: str | None) -> datetime:
    """`now` on the person's own clock. An absent or unknown zone reads as the
    default rather than failing: a wrong hour is recoverable, a crashed sweep is not."""
    moment = now if now.tzinfo is not None else now.replace(tzinfo=UTC)
    return moment.astimezone(_zone(timezone_name or DEFAULT_TIMEZONE))


def local_today(now: datetime, timezone_name: str | None) -> date:
    """The calendar day it is for the person at the instant `now`."""
    return local_now(now, timezone_name).date()
