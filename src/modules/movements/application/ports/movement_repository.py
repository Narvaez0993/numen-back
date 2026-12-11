from dataclasses import dataclass
from typing import Protocol
from uuid import UUID

from src.modules.movements.domain.entities.movement import Movement, MovementType


@dataclass(frozen=True)
class MovementQuery:
    """Listing filters. Dates are inclusive `YYYY-MM-DD` bounds."""

    user_id: UUID
    date_from: str | None = None
    date_to: str | None = None
    type: MovementType | None = None
    source_id: str | None = None
    category_id: str | None = None
    pocket_id: str | None = None
    counted_in: str | None = None
    """`YYYY-MM`: only the incomes that **count in** that month while having happened in the
    one before. It replaces the date bounds — those answer "when did it happen", this one
    "what arrived early for this month"."""
    limit: int = 100


@dataclass(frozen=True)
class MovementTotals:
    """What a date range added up to, by kind. Transfers are excluded from both
    totals: moving money between your own sources is neither spending nor earning."""

    expense_total: int = 0
    income_total: int = 0
    count: int = 0


@dataclass(frozen=True)
class CategorySpend:
    """Expenses of a date range grouped by category.

    `category_id is None` is the unclassified bucket — a real state worth showing
    (and what the assistant's rule-based insights will want to flag).
    """

    category_id: str | None
    spent: int
    count: int


@dataclass(frozen=True)
class PocketSpend:
    """Expenses carrying a pocket's id, grouped by pocket. Pockets with no expense in
    the range are absent."""

    pocket_id: str
    spent: int
    count: int


@dataclass(frozen=True)
class AccountSpend:
    """Expenses **paid from** an account, grouped by account — the cards' charges and a
    debt's write-off have another source type and never land here."""

    account_id: str
    spent: int
    count: int


@dataclass(frozen=True)
class DebtTransfer:
    """One movement that touched a debt.

    `into_debt` says which way it went, and nothing more — what that MEANS depends on
    which way the debt runs, and this module does not know that. Money arriving into a
    debt is a loan when they owe me and a repayment when I owe them; the debts module
    reads the flag against its own direction.

    `movement_type` separates the cash that crossed (`transfer`) from the claim given
    up (`expense`, the write-off). Both leave the debt, and counting a write-off as a
    repayment would report a person as having paid what they never paid.
    """

    debt_id: str
    movement_id: str
    amount: int
    occurred_on: str
    description: str
    into_debt: bool
    movement_type: str


@dataclass(frozen=True)
class GoalFunds:
    """What a goal's pocket holds: transfers in minus transfers out.

    There is no stored balance behind this — the pocket's money IS these movements,
    which is why it can never drift. `first_in_on` feeds the contribution-pace
    projection (goals owns that math; this is just the raw material).
    """

    goal_id: str
    saved: int
    first_in_on: str | None


@dataclass(frozen=True)
class DaySpend:
    """Expenses of one calendar day. Only days with movements appear —
    the reader decides whether an absent day means zero or "not yet"."""

    day: str
    spent: int
    count: int


@dataclass(frozen=True)
class MerchantSpend:
    """Expenses of a date range grouped by **what the user typed**.

    There is no merchant catalog: the description is free text, so "Exito", "exito "
    and "EXITO" are one merchant here (grouped case- and space-insensitively) and
    `label` carries the most recent spelling — the one the user last chose.
    """

    label: str
    spent: int
    count: int


class MovementRepository(Protocol):
    """Outbound port: persistence and aggregate reads of `Movement` (per user)."""

    async def search(self, query: MovementQuery) -> list[Movement]: ...

    async def find(self, user_id: UUID, movement_id: str) -> Movement | None: ...

    async def save(self, movement: Movement) -> None: ...

    async def delete(self, user_id: UUID, movement_id: str) -> None: ...

    async def totals(self, user_id: UUID, date_from: str, date_to: str) -> MovementTotals:
        """Sums the range **in the store**, not in memory: a month with 2.000
        movements must cost the same as one with 20. An income marked `counts_in` counts
        on the first day of that month instead of its own date (expenses never move)."""
        ...

    async def spend_by_category(
        self, user_id: UUID, date_from: str, date_to: str
    ) -> list[CategorySpend]:
        """Expenses grouped by category, biggest first."""
        ...

    async def spend_by_pocket(
        self,
        user_id: UUID,
        date_from: str | None,
        date_to: str | None,
        pocket_ids: list[str] | None = None,
    ) -> list[PocketSpend]:
        """Expenses grouped by `pocket_id`, biggest first. **Either bound may be left
        out**: no bounds is all time, which is how a pocket's balance is measured (what it
        was given is not monthly, so what it spent cannot be either). `pocket_ids` narrows
        the group to the pockets asked for."""
        ...

    async def spend_by_account(
        self, user_id: UUID, date_from: str, date_to: str
    ) -> list[AccountSpend]:
        """Expenses grouped by the account they were paid from, biggest first."""
        ...

    async def spend_by_day(self, user_id: UUID, date_from: str, date_to: str) -> list[DaySpend]:
        """Expenses grouped by day, chronological. Days without spending are absent."""
        ...

    async def top_merchants(
        self,
        user_id: UUID,
        date_from: str,
        date_to: str,
        category_id: str | None,
        limit: int,
    ) -> list[MerchantSpend]:
        """Where the money of a category actually went, biggest first.

        `category_id=None` means the unclassified bucket, not "any category": it is a
        filter on the same field the listing uses.
        """
        ...

    async def top_merchants_overall(
        self, user_id: UUID, date_from: str, date_to: str, limit: int
    ) -> list[MerchantSpend]:
        """Where the period's money went, category-blind — the weekly review's
        biggest merchant. A separate question on purpose: overloading
        `category_id=None` above would silently rank only the unclassified
        bucket, which is exactly the bug this method exists to prevent."""
        ...

    async def goal_funds(self, user_id: UUID) -> list[GoalFunds]:
        """Per goal: transfers in minus out, and the day of the first contribution."""
        ...

    async def debt_transfers(self, user_id: UUID) -> list[DebtTransfer]:
        """Every transfer touching a debt, oldest first. Rows rather than a sum: a
        debt shows its instalments one by one, and each one IS a movement the user
        can open."""
        ...
