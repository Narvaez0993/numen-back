"""The hourly sweep: who gets a reminder now, and that nobody gets it twice."""

from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest

from src.modules.notifications.application.ports.push_sender import PushOutcome
from src.modules.notifications.application.use_cases.send_payment_reminders import (
    SendPaymentRemindersUseCase,
)
from src.modules.notifications.domain.due_payments import LoanTerms, SubscriptionSchedule
from src.modules.notifications.domain.entities.device import Device
from src.modules.notifications.domain.entities.notification_settings import (
    NotificationSettings,
)

from .fakes import (
    FIXED_NOW,
    FakeDeviceRepository,
    FakeLoanReader,
    FakePushSender,
    FakeRecipientReader,
    FakeSettingsRepository,
    FakeSubscriptionReader,
    FixedClock,
    device,
    loan,
    schedule,
)

USER = uuid4()
# Local "today" for someone in Bogotá at FIXED_NOW, and the day after.
TODAY = "2026-12-16"
TOMORROW = "2026-12-17"


class World:
    """One person with reminders on, a phone in Bogotá and Netflix due tomorrow,
    unless a test says otherwise."""

    def __init__(
        self,
        *,
        settings: NotificationSettings | None = None,
        devices: list[Device] | None = None,
        schedules: list[SubscriptionSchedule] | None = None,
        loans: list[LoanTerms] | None = None,
        outcomes: dict[str, PushOutcome] | None = None,
        recipient: FakeRecipientReader | None = None,
        now: datetime = FIXED_NOW,
    ) -> None:
        self.settings = FakeSettingsRepository(
            [settings or NotificationSettings(user_id=USER, enabled=True)]
        )
        self.devices = FakeDeviceRepository(devices if devices is not None else [device(USER)])
        self.subscriptions = FakeSubscriptionReader(
            schedules if schedules is not None else [schedule(charge_dates=(TOMORROW,))]
        )
        self.push = FakePushSender(outcomes)
        self.clock = FixedClock(now)
        self.use_case = SendPaymentRemindersUseCase(
            settings_repository=self.settings,
            device_repository=self.devices,
            recipient_reader=recipient or FakeRecipientReader(),
            subscription_reader=self.subscriptions,
            loan_reader=FakeLoanReader(loans),
            push_sender=self.push,
            clock=self.clock,
        )

    def last_sent_on(self, user_id: UUID = USER) -> str | None:
        return self.settings.by_user[user_id].last_sent_on


async def test_at_their_hour_a_person_gets_one_push_about_what_is_near() -> None:
    world = World()

    counts = await world.use_case.execute()

    assert counts == {"users": 1, "pushes": 1, "devices_removed": 0}
    [(token, message)] = world.push.sent
    assert token == "token-1"
    assert (message.title, message.body) == ("Mañana se paga Netflix", "$89.900")
    assert world.last_sent_on() == TODAY
    # It asks for today through the longest lead, in the person's own dates.
    assert world.subscriptions.windows == [(TODAY, "2026-12-23")]


async def test_the_message_is_in_the_persons_language() -> None:
    world = World(recipient=FakeRecipientReader(language="en"))

    await world.use_case.execute()

    assert world.push.sent[0][1].title == "Netflix is due tomorrow"


async def test_subscriptions_and_loans_share_one_message() -> None:
    world = World(loans=[loan(pay_day=16)])

    await world.use_case.execute()

    [(_, message)] = world.push.sent
    assert message.title == "Tienes 2 pagos cerca"
    assert message.body == "Hipoteca · hoy · $1.720.720\nNetflix · mañana · $89.900"


@pytest.mark.parametrize("hours", [-1, 1, 5, 12])
async def test_outside_their_hour_nothing_is_sent(hours: int) -> None:
    world = World(now=FIXED_NOW + timedelta(hours=hours))

    counts = await world.use_case.execute()

    assert counts["pushes"] == 0
    assert world.push.sent == []
    assert world.last_sent_on() is None


async def test_the_hour_is_the_persons_own_not_the_servers() -> None:
    """13:00 UTC is 08:00 in Bogotá and 14:00 in Madrid: the same instant reminds
    one of them and not the other."""
    bogota, madrid = uuid4(), uuid4()
    world = World(
        devices=[device(bogota, "bog"), device(madrid, "mad", utc_offset_minutes=60)],
    )
    world.settings.by_user = {
        bogota: NotificationSettings(user_id=bogota, enabled=True, hour=8),
        madrid: NotificationSettings(user_id=madrid, enabled=True, hour=8),
    }

    await world.use_case.execute()
    assert [token for token, _ in world.push.sent] == ["bog"]

    # Six hours earlier it was 08:00 in Madrid, and still the night before in Bogotá.
    world.push.sent.clear()
    world.settings.by_user[bogota] = NotificationSettings(user_id=bogota, enabled=True)
    world.clock.current = FIXED_NOW - timedelta(hours=6)
    await world.use_case.execute()
    assert [token for token, _ in world.push.sent] == ["mad"]


async def test_the_local_date_decides_what_today_is() -> None:
    """23:00 UTC on the 16th is already 09:00 on the 17th at UTC+10."""
    world = World(
        settings=NotificationSettings(user_id=USER, enabled=True, hour=9),
        devices=[device(USER, utc_offset_minutes=600)],
        schedules=[schedule(remind="none", charge_dates=("2026-12-17",))],
        now=datetime(2026, 12, 16, 23, 0, tzinfo=UTC),
    )

    await world.use_case.execute()

    assert world.push.sent[0][1].title == "¿Netflix ya te cobró?"
    assert world.last_sent_on() == "2026-12-17"
    assert world.subscriptions.windows == [("2026-12-17", "2026-12-24")]


async def test_the_phone_registered_last_says_where_the_person_is() -> None:
    world = World(
        devices=[
            device(USER, "old", utc_offset_minutes=60, registered_at=FIXED_NOW - timedelta(days=9)),
            device(USER, "new", registered_at=FIXED_NOW - timedelta(days=1)),
        ],
    )

    await world.use_case.execute()

    # Bogotá's hour applies, and every phone of theirs gets the push.
    assert sorted(token for token, _ in world.push.sent) == ["new", "old"]


async def test_a_second_run_the_same_day_sends_nothing() -> None:
    world = World()

    await world.use_case.execute()
    again = await world.use_case.execute()

    assert again == {"users": 0, "pushes": 0, "devices_removed": 0}
    assert len(world.push.sent) == 1


async def test_the_next_day_they_are_reminded_again() -> None:
    world = World(schedules=[schedule(charge_dates=(TOMORROW, "2026-12-18"), remind="same_day")])
    world.settings.by_user[USER] = NotificationSettings(
        user_id=USER, enabled=True, last_sent_on=TODAY
    )

    await world.use_case.execute()
    assert world.push.sent == []

    world.clock.current = FIXED_NOW + timedelta(days=1)
    await world.use_case.execute()
    assert len(world.push.sent) == 1
    assert world.last_sent_on() == TOMORROW


async def test_a_day_with_nothing_near_sends_nothing_and_leaves_no_mark() -> None:
    world = World(schedules=[schedule(charge_dates=("2026-12-20",))], loans=[loan(pay_day=25)])

    counts = await world.use_case.execute()

    assert counts["pushes"] == 0
    assert world.push.sent == []
    assert world.last_sent_on() is None


async def test_reminders_turned_off_or_no_phone_means_nobody_is_asked_anything() -> None:
    off = World(settings=NotificationSettings(user_id=USER, enabled=False))
    await off.use_case.execute()
    assert off.push.sent == []

    no_phone = World(devices=[])
    await no_phone.use_case.execute()
    assert no_phone.push.sent == []
    assert no_phone.subscriptions.windows == []


async def test_an_account_that_no_longer_exists_is_skipped() -> None:
    world = World(recipient=FakeRecipientReader(known=False))

    await world.use_case.execute()

    assert world.push.sent == []


async def test_a_token_the_push_service_gave_up_on_is_forgotten() -> None:
    world = World(
        devices=[device(USER, "dead"), device(USER, "alive")],
        outcomes={"dead": "unregistered"},
    )

    counts = await world.use_case.execute()

    assert counts == {"users": 1, "pushes": 1, "devices_removed": 1}
    assert [d.token for d in world.devices.devices] == ["alive"]
    assert world.last_sent_on() == TODAY


async def test_when_every_send_fails_the_day_is_not_marked_so_a_rerun_tries_again() -> None:
    world = World(outcomes={"token-1": "failed"})

    counts = await world.use_case.execute()

    assert counts["pushes"] == 0
    assert world.last_sent_on() is None
    assert [d.token for d in world.devices.devices] == ["token-1"]

    world.push.outcomes = {}
    await world.use_case.execute()
    assert world.last_sent_on() == TODAY


async def test_one_failed_phone_does_not_hold_back_the_mark_when_another_was_reached() -> None:
    world = World(
        devices=[device(USER, "flaky"), device(USER, "fine")],
        outcomes={"flaky": "failed"},
    )

    await world.use_case.execute()

    assert world.last_sent_on() == TODAY
    assert len(world.devices.devices) == 2


async def test_one_persons_broken_data_does_not_cost_the_others_their_reminder() -> None:
    broken, fine = uuid4(), uuid4()
    world = World(devices=[device(broken, "a"), device(fine, "b")])
    world.settings.by_user = {
        broken: NotificationSettings(user_id=broken, enabled=True),
        fine: NotificationSettings(user_id=fine, enabled=True),
    }

    class ExplodingOnce(FakeSubscriptionReader):
        async def schedules(
            self, user_id: UUID, date_from: str, date_to: str
        ) -> list[SubscriptionSchedule]:
            if user_id == broken:
                raise RuntimeError("boom")
            return await super().schedules(user_id, date_from, date_to)

    world.use_case.subscription_reader = ExplodingOnce([schedule(charge_dates=(TOMORROW,))])

    counts = await world.use_case.execute()

    assert counts["users"] == 1
    assert [token for token, _ in world.push.sent] == ["b"]
