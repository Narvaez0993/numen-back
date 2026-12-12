from dataclasses import dataclass
from typing import Protocol
from uuid import UUID


@dataclass(frozen=True)
class CapView:
    id: str
    """The budget's id — what a "raise this cap" play needs to execute."""
    target: int
    spent: int
    remaining: int
    """Goes negative when over — budgets says it, never clips it."""
    per_day: int | None
    projected: int | None
    over: int | None
    used: float
    """`spent / target`, unclamped — the 80% alert threshold reads this."""
    runs_out_on: str | None = None
    """`YYYY-MM-DD` the cap is spent at the month's pace; `None` when it lasts, when
    the month is too young to say, or when it is already spent."""


@dataclass(frozen=True)
class CategoryCapView:
    id: str
    category_id: str
    target: int
    spent: int
    remaining: int
    over: int | None
    used: float
    per_day: int | None = None
    """The ceiling for each remaining day (`remaining // days_left`), `None` once spent."""
    runs_out_on: str | None = None


@dataclass(frozen=True)
class PocketCapView:
    """A pocket's cap. Travels with ids only — budgets never names things; the
    caller resolves the pocket's name from the accounts overview."""

    id: str
    pocket_id: str
    account_id: str
    target: int
    spent: int
    remaining: int
    over: int | None
    used: float
    per_day: int | None = None
    runs_out_on: str | None = None


@dataclass(frozen=True)
class AccountCapView:
    """An account's cap: what leaves the account in the month, pockets included."""

    id: str
    account_id: str
    target: int
    spent: int
    remaining: int
    over: int | None
    used: float
    per_day: int | None = None
    runs_out_on: str | None = None


@dataclass(frozen=True)
class BudgetsView:
    """The caps are NOT additive (an expense can count in a category, a pocket and an
    account at once) — every reader treats each one as its own warning."""

    period: str
    days_left: int
    month: CapView | None
    categories: tuple[CategoryCapView, ...]
    pockets: tuple[PocketCapView, ...] = ()
    accounts: tuple[AccountCapView, ...] = ()
    days_elapsed: int = 0
    """Days of the month already lived, today included (budgets' own count)."""
    total_days: int = 0
    """The month's length; `0` only on views built without a snapshot."""


class BudgetsReader(Protocol):
    async def snapshot(self, user_id: UUID, currency: str, today: str) -> BudgetsView: ...
