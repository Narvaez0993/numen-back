"""The hour a reminder goes out: the account's time zone when it has one, the
phone's UTC offset when it does not."""

from datetime import UTC, datetime
from uuid import uuid4

from src.modules.notifications.domain.entities.notification_settings import (
    NotificationSettings,
)
from src.modules.notifications.domain.reminder_clock import reminder_clock

from .fakes import FakeRecipientReader, device, schedule
from .test_send_payment_reminders import World

MADRID = "Europe/Madrid"


def test_the_zone_decides_when_there_is_one() -> None:
    # 07:00 UTC is 08:00 in Madrid in winter; the phone's stale offset says Bogotá.
    local = reminder_clock(datetime(2026, 1, 15, 7, 0, tzinfo=UTC), MADRID, -300)
    assert (local.hour, local.day) == (8, 15)


def test_daylight_saving_keeps_eight_in_the_morning_at_eight() -> None:
    """A phone that registered in winter reported +60. In summer the offset would
    send the 8 o'clock reminder at 9; the zone does not."""
    winter = datetime(2026, 1, 15, 7, 0, tzinfo=UTC)
    summer = datetime(2026, 7, 15, 6, 0, tzinfo=UTC)
    assert reminder_clock(winter, MADRID, 60).hour == 8
    assert reminder_clock(summer, MADRID, 60).hour == 8
    assert reminder_clock(summer, None, 60).hour == 7  # what the offset alone says


def test_far_from_utc_the_local_date_follows_the_zone() -> None:
    local = reminder_clock(datetime(2026, 12, 17, 5, 0, tzinfo=UTC), "Pacific/Honolulu", 0)
    assert (local.day, local.hour) == (16, 19)


def test_without_a_zone_or_with_a_broken_one_the_phones_offset_is_used() -> None:
    now = datetime(2026, 12, 16, 13, 0, tzinfo=UTC)
    assert reminder_clock(now, None, -300).hour == 8
    assert reminder_clock(now, "", -300).hour == 8
    assert reminder_clock(now, "Not/AZone", 600).hour == 23


async def test_the_sweep_uses_the_accounts_zone_over_a_stale_phone_offset() -> None:
    """It is 08:00 in Madrid (summer, UTC+2). The phone last said +60, which reads
    07:00 — by the offset alone nobody would be reminded at this instant."""
    user = uuid4()
    summer_morning = datetime(2026, 7, 15, 6, 0, tzinfo=UTC)

    def world(timezone: str | None) -> World:
        return World(
            settings=NotificationSettings(user_id=user, enabled=True, hour=8),
            devices=[device(user, utc_offset_minutes=60)],
            schedules=[schedule(charge_dates=("2026-07-16",))],
            recipient=FakeRecipientReader(currency="EUR", timezone=timezone),
            now=summer_morning,
        )

    with_zone = world(MADRID)
    await with_zone.use_case.execute()
    assert len(with_zone.push.sent) == 1
    assert with_zone.last_sent_on(user) == "2026-07-15"

    without = world(None)
    await without.use_case.execute()
    assert without.push.sent == []
