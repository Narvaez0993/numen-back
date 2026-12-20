from dataclasses import dataclass
from datetime import datetime, timedelta
from uuid import UUID

from src.modules.subscriptions.application.ports.charge_repository import (
    ChargeAlreadyOpenError,
    ChargeRepository,
)
from src.modules.subscriptions.application.ports.subscription_repository import (
    SubscriptionRepository,
)
from src.modules.subscriptions.application.ports.timezone_reader import TimezoneReader
from src.modules.subscriptions.domain.entities.subscription import Subscription
from src.modules.subscriptions.domain.entities.subscription_charge import SubscriptionCharge
from src.modules.subscriptions.domain.schedule import CATCH_UP_DAYS, occurrences
from src.shared.application.ports.clock import Clock
from src.shared.domain.timezones import local_today


@dataclass
class OpenDueChargesUseCase:
    """Opens a pending charge for everything due today, across every tenant.

    "Today" is each owner's own day: the job runs every hour, so a charge due on the
    5th opens when the 5th starts where that person lives, not when it starts in UTC.

    Two guards keep this from surprising anyone:

    - it looks back only `CATCH_UP_DAYS`, so a worker that was down for an hour does
      not skip a charge and a worker that was down for a month does not dump thirty
      of them on the user;
    - it never opens a charge for a date **before the subscription existed**. An
      anchor in the past is legitimate ("I have paid this since January") and must
      not turn into six months of retroactive expenses.

    Opening is idempotent by unique index: a second run for the same day is a no-op.
    """

    subscription_repository: SubscriptionRepository
    charge_repository: ChargeRepository
    clock: Clock
    timezone_reader: TimezoneReader

    async def execute(self) -> int:
        """Returns how many charges were opened, for the job log."""
        now = self.clock.now()
        zones: dict[UUID, str] = {}

        opened = 0
        for subscription in await self.subscription_repository.list_active():
            zone = zones.get(subscription.user_id)
            if zone is None:
                zone = await self.timezone_reader.timezone_of(subscription.user_id)
                zones[subscription.user_id] = zone
            today = local_today(now, zone)
            date_from = (today - timedelta(days=CATCH_UP_DAYS)).isoformat()
            for due_on in occurrences(subscription, date_from, today.isoformat()):
                if self._predates(subscription.created_at, zone, due_on):
                    continue
                if await self._open(subscription, due_on):
                    opened += 1
        return opened

    @staticmethod
    def _predates(created_at: datetime, zone: str, due_on: str) -> bool:
        """Due before the day the subscription was created, on its owner's calendar."""
        return due_on < local_today(created_at, zone).isoformat()

    async def _open(self, subscription: Subscription, due_on: str) -> bool:
        charge = SubscriptionCharge.open(
            user_id=subscription.user_id,
            subscription_id=subscription.id,
            due_on=due_on,
            amount=subscription.amount,
            currency=subscription.currency,
            opened_at=self.clock.now(),
        )
        try:
            await self.charge_repository.open(charge)
        except ChargeAlreadyOpenError:
            # Already opened by an earlier run — the unique index is the guard.
            return False
        return True
