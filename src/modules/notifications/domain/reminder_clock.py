"""What time it is for the person a reminder is about to reach."""

from datetime import datetime, timedelta

from src.shared.domain.timezones import is_valid_timezone, local_now


def reminder_clock(now: datetime, timezone: str | None, utc_offset_minutes: int) -> datetime:
    """The person's wall clock at `now`.

    Their account's time zone decides when there is one: the hour they chose stays
    put across daylight-saving changes, which a stored offset cannot do. Without a
    zone (an account that never reported it) the offset their phone last sent is
    used, exactly as before.
    """
    if timezone and is_valid_timezone(timezone):
        return local_now(now, timezone)
    return now + timedelta(minutes=utc_offset_minutes)
