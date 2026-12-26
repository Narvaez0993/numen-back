from dataclasses import dataclass
from typing import Protocol
from uuid import UUID


@dataclass(frozen=True)
class SubscriptionView:
    id: str
    name: str
    amount: int | None
    """`None`: the amount is not known — it only reminds."""
    frequency: str
    next_charge_on: str | None
    """`None` means paused."""
    first_charge_on: str
    """The schedule's anchor — the day of the very first charge. A subscription whose
    anchor falls in a month is NEW in that month."""
    source_type: str = "account"
    source_id: str = ""
    category_id: str | None = None
    remind: str = "day_before"
    active: bool = True


@dataclass(frozen=True)
class SubscriptionsView:
    monthly_total: int
    yearly_total: int
    subscriptions: tuple[SubscriptionView, ...]


@dataclass(frozen=True)
class UpcomingChargeView:
    subscription_id: str
    subscription_name: str
    amount: int | None
    due_on: str
    status: str
    """`pending` (due, awaiting an answer) or `scheduled`. Settled charges never
    appear here — they already live inside the month's expenses."""
    charge_id: str | None
    """Present only when `pending` — what confirm/skip act on."""


def with_amount(charges: tuple[UpcomingChargeView, ...]) -> tuple[UpcomingChargeView, ...]:
    """The charges a money story can talk about. One without an amount is a reminder,
    not a figure: the stories and the feed leave it to the push and to Home."""
    return tuple(c for c in charges if c.amount is not None)


class SubscriptionsReader(Protocol):
    async def subscriptions(
        self, user_id: UUID, currency: str, today: str
    ) -> SubscriptionsView: ...

    async def upcoming_charges(
        self, user_id: UUID, currency: str, date_from: str, date_to: str, limit: int = 10
    ) -> tuple[UpcomingChargeView, ...]: ...
