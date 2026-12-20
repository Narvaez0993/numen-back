import logging
from dataclasses import dataclass
from datetime import datetime, timedelta

from src.modules.notifications.application.ports.device_repository import DeviceRepository
from src.modules.notifications.application.ports.payments_reader import (
    LoanTermsReader,
    SubscriptionScheduleReader,
)
from src.modules.notifications.application.ports.push_sender import PushSender
from src.modules.notifications.application.ports.recipient_reader import RecipientReader
from src.modules.notifications.application.ports.settings_repository import SettingsRepository
from src.modules.notifications.domain.due_payments import MAX_LEAD_DAYS, due_items
from src.modules.notifications.domain.entities.notification_settings import (
    NotificationSettings,
)
from src.modules.notifications.domain.reminder_clock import reminder_clock
from src.modules.notifications.domain.reminder_message import compose_reminder
from src.shared.application.ports.clock import Clock

logger = logging.getLogger(__name__)


@dataclass
class SendPaymentRemindersUseCase:
    """Sends each person the one reminder of their day, at the hour they chose.

    Runs every hour for everyone, and almost always does nothing: a person is only
    considered when it is their hour, where they are. Their clock comes from the time
    zone on their account, so daylight saving never moves "8 in the morning"; an
    account that never reported a zone falls back to the UTC offset its phone last
    sent, as it always did.

    One message covers every payment near them, so a day with five charges is one
    push and not five. `last_sent_on` makes a repeated run harmless. A day with
    nothing to say leaves no mark at all.
    """

    settings_repository: SettingsRepository
    device_repository: DeviceRepository
    recipient_reader: RecipientReader
    subscription_reader: SubscriptionScheduleReader
    loan_reader: LoanTermsReader
    push_sender: PushSender
    clock: Clock

    async def execute(self) -> dict[str, int]:
        """Returns how many people were reminded and how many pushes went out."""
        now = self.clock.now()
        counts = {"users": 0, "pushes": 0, "devices_removed": 0}
        for settings in await self.settings_repository.list_enabled():
            try:
                pushes, removed = await self._remind(settings, now)
            except Exception:
                # One person's bad data must not cost everyone else their reminder.
                logger.exception(
                    "payment_reminder_failed", extra={"user_id": str(settings.user_id)}
                )
                continue
            counts["users"] += 1 if pushes else 0
            counts["pushes"] += pushes
            counts["devices_removed"] += removed
        return counts

    async def _remind(self, settings: NotificationSettings, now: datetime) -> tuple[int, int]:
        devices = await self.device_repository.list_by_user(settings.user_id)
        if not devices:
            return 0, 0

        recipient = await self.recipient_reader.find(settings.user_id)
        if recipient is None:
            return 0, 0

        # The phone that spoke last knows best where the person is.
        latest = max(devices, key=lambda device: device.registered_at)
        local = reminder_clock(now, recipient.timezone, latest.utc_offset_minutes)
        today = local.date()
        if local.hour != settings.hour or settings.last_sent_on == today.isoformat():
            return 0, 0

        items = due_items(
            today,
            await self.subscription_reader.schedules(
                settings.user_id,
                today.isoformat(),
                (today + timedelta(days=MAX_LEAD_DAYS)).isoformat(),
            ),
            await self.loan_reader.loans(settings.user_id),
            recipient.currency,
        )
        if not items:
            return 0, 0

        message = compose_reminder(items, recipient.language)
        sent = removed = 0
        reached_the_service = False
        for device in devices:
            outcome = await self.push_sender.send(device.token, message)
            if outcome == "unregistered":
                await self.device_repository.delete_token(device.token)
                removed += 1
            elif outcome == "sent":
                sent += 1
            reached_the_service = reached_the_service or outcome != "failed"
        # If every send failed outright nothing is marked, so a re-run within the
        # hour gets another go at it.
        if reached_the_service:
            await self.settings_repository.mark_sent(settings.user_id, today.isoformat())
        return sent, removed
