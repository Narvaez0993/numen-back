from dataclasses import dataclass
from uuid import UUID

from src.modules.notifications.domain.due_payments import SubscriptionSchedule
from src.modules.subscriptions.application.ports.subscription_repository import (
    SubscriptionRepository,
)
from src.modules.subscriptions.domain.schedule import occurrences


@dataclass
class SubscriptionsScheduleReader:
    """`SubscriptionScheduleReader` backed by the subscriptions module.

    The charge days come from that module's own `occurrences`, so a reminder can
    never disagree with the engine that opens the charges about when one is due.
    """

    subscription_repository: SubscriptionRepository

    async def schedules(
        self, user_id: UUID, date_from: str, date_to: str
    ) -> list[SubscriptionSchedule]:
        subscriptions = await self.subscription_repository.list_by_user(user_id, only_active=True)
        return [
            SubscriptionSchedule(
                name=subscription.name,
                amount=subscription.amount,
                currency=subscription.currency,
                remind=subscription.remind,
                charge_dates=tuple(occurrences(subscription, date_from, date_to)),
            )
            for subscription in subscriptions
        ]
