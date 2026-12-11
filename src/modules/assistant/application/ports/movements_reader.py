from dataclasses import dataclass
from typing import Protocol
from uuid import UUID


@dataclass(frozen=True)
class CategorySpendView:
    category_id: str | None
    spent: int
    count: int


@dataclass(frozen=True)
class PeriodSummaryView:
    date_from: str
    date_to: str
    expense_total: int
    income_total: int
    count: int
    by_category: tuple[CategorySpendView, ...]


@dataclass(frozen=True)
class MovementView:
    id: str
    type: str
    description: str
    amount: int
    occurred_on: str
    category_id: str | None


@dataclass(frozen=True)
class MovementRowView:
    """One movement as the proactive stories read it — every field a rule needs to
    tell a purchase from a charge, a pocket from an account, and an income that
    counts in the month after its date."""

    id: str
    type: str
    amount: int
    description: str
    category_id: str | None
    occurred_on: str
    subscription_id: str | None
    """Set only on a subscription's charge — never a "small purchase"."""
    source_type: str
    """`account` | `credit_card` | `debt` (a write-off, not a purchase)."""
    source_id: str
    pocket_id: str | None
    counts_in: str | None
    """`YYYY-MM`, only on an income that counts in the month after its date."""


@dataclass(frozen=True)
class MerchantView:
    label: str
    spent: int
    count: int


@dataclass(frozen=True)
class DaySpendView:
    day: str
    spent: int
    count: int


class MovementsReader(Protocol):
    """One port, several questions to the same source — like overview's reader."""

    async def summary(self, user_id: UUID, date_from: str, date_to: str) -> PeriodSummaryView: ...

    async def recent(self, user_id: UUID, limit: int) -> tuple[MovementView, ...]: ...

    async def top_merchants(
        self, user_id: UUID, date_from: str, date_to: str, limit: int
    ) -> tuple[MerchantView, ...]: ...

    async def spend_by_day(
        self, user_id: UUID, date_from: str, date_to: str
    ) -> tuple[DaySpendView, ...]:
        """Chronological; days without spending are absent."""
        ...

    async def list(
        self, user_id: UUID, date_from: str, date_to: str, type: str | None = None
    ) -> tuple[MovementRowView, ...]:
        """Movements of a date range (inclusive), newest first, `type` optional.
        Capped by the movements module (1000 rows): callers that span several months
        ask month by month."""
        ...
