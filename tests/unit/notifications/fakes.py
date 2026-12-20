from datetime import UTC, datetime
from uuid import UUID

from src.modules.notifications.application.ports.push_sender import PushOutcome
from src.modules.notifications.application.ports.recipient_reader import Recipient
from src.modules.notifications.domain.due_payments import LoanTerms, SubscriptionSchedule
from src.modules.notifications.domain.entities.device import Device
from src.modules.notifications.domain.entities.notification_settings import (
    NotificationSettings,
)
from src.modules.notifications.domain.reminder_message import ReminderMessage

# 13:00 UTC is 08:00 in Bogotá (UTC-5), the default reminder hour.
FIXED_NOW = datetime(2026, 12, 16, 13, 0, 0, tzinfo=UTC)
BOGOTA = -300


class FixedClock:
    def __init__(self, now: datetime = FIXED_NOW) -> None:
        self.current = now

    def now(self) -> datetime:
        return self.current


class FakeDeviceRepository:
    def __init__(self, devices: list[Device] | None = None) -> None:
        self.devices = list(devices or [])

    async def upsert(self, device: Device) -> None:
        self.devices = [d for d in self.devices if d.token != device.token]
        self.devices.append(device)

    async def list_by_user(self, user_id: UUID) -> list[Device]:
        return [d for d in self.devices if d.user_id == user_id]

    async def delete(self, user_id: UUID, token: str) -> None:
        self.devices = [d for d in self.devices if not (d.token == token and d.user_id == user_id)]

    async def delete_token(self, token: str) -> None:
        self.devices = [d for d in self.devices if d.token != token]


class FakeSettingsRepository:
    def __init__(self, settings: list[NotificationSettings] | None = None) -> None:
        self.by_user = {s.user_id: s for s in settings or []}

    async def find(self, user_id: UUID) -> NotificationSettings | None:
        return self.by_user.get(user_id)

    async def save(self, settings: NotificationSettings) -> None:
        self.by_user[settings.user_id] = settings

    async def list_enabled(self) -> list[NotificationSettings]:
        return [s for s in self.by_user.values() if s.enabled]

    async def mark_sent(self, user_id: UUID, sent_on: str) -> None:
        self.by_user[user_id] = self.by_user[user_id].with_changes(last_sent_on=sent_on)


class FakeRecipientReader:
    def __init__(
        self,
        language: str = "es",
        currency: str = "COP",
        known: bool = True,
        timezone: str | None = None,
    ) -> None:
        self.recipient = (
            Recipient(language=language, currency=currency, timezone=timezone) if known else None
        )

    async def find(self, user_id: UUID) -> Recipient | None:
        return self.recipient


class FakeSubscriptionReader:
    """Hands back what it was given and remembers the window it was asked for."""

    def __init__(self, schedules: list[SubscriptionSchedule] | None = None) -> None:
        self.items = list(schedules or [])
        self.windows: list[tuple[str, str]] = []

    async def schedules(
        self, user_id: UUID, date_from: str, date_to: str
    ) -> list[SubscriptionSchedule]:
        self.windows.append((date_from, date_to))
        return self.items


class FakeLoanReader:
    def __init__(self, loans: list[LoanTerms] | None = None) -> None:
        self.items = list(loans or [])

    async def loans(self, user_id: UUID) -> list[LoanTerms]:
        return self.items


class FakePushSender:
    """Answers per token; anything not listed is delivered."""

    def __init__(self, outcomes: dict[str, PushOutcome] | None = None) -> None:
        self.outcomes = outcomes or {}
        self.sent: list[tuple[str, ReminderMessage]] = []

    async def send(self, token: str, message: ReminderMessage) -> PushOutcome:
        self.sent.append((token, message))
        return self.outcomes.get(token, "sent")


def device(
    user_id: UUID,
    token: str = "token-1",
    *,
    utc_offset_minutes: int = BOGOTA,
    registered_at: datetime = FIXED_NOW,
) -> Device:
    return Device(
        token=token,
        user_id=user_id,
        platform="android",
        utc_offset_minutes=utc_offset_minutes,
        registered_at=registered_at,
    )


def schedule(
    name: str = "Netflix",
    *,
    amount: int = 89_900,
    remind: str = "day_before",
    charge_dates: tuple[str, ...] = (),
    currency: str = "COP",
) -> SubscriptionSchedule:
    return SubscriptionSchedule(
        name=name, amount=amount, currency=currency, remind=remind, charge_dates=charge_dates
    )


def loan(
    name: str = "Hipoteca",
    *,
    monthly_payment: float = 1_720_720.4,
    balance: float = 142_350_000,
    pay_day: int = 17,
    remind: str = "day_before",
) -> LoanTerms:
    return LoanTerms(
        name=name,
        monthly_payment=monthly_payment,
        balance=balance,
        pay_day=pay_day,
        remind=remind,
    )
