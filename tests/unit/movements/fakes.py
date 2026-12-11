from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from typing import TypeVar
from uuid import UUID, uuid4

from src.modules.movements.application.ports.idempotency_store import (
    IdempotencyConflictError,
)
from src.modules.movements.application.ports.movement_repository import (
    AccountSpend,
    CategorySpend,
    DaySpend,
    GoalFunds,
    MovementQuery,
    MovementTotals,
    PocketSpend,
)
from src.modules.movements.application.ports.source_ledger import SourceSnapshot
from src.modules.movements.domain.entities.movement import Movement, SourceRef

FIXED_NOW = datetime(2026, 7, 25, 12, 0, 0, tzinfo=UTC)
TODAY = "2026-07-25"
CURRENCY = "COP"

T = TypeVar("T")


class FixedClock:
    def now(self) -> datetime:
        return FIXED_NOW


class ImmediateUnitOfWork:
    """Runs the operation without a transaction — enough to assert the writes.

    Atomicity itself is a Mongo behavior, verified end-to-end against docker.
    """

    def __init__(self) -> None:
        self.calls = 0

    async def atomic(self, operation: Callable[[], Awaitable[T]]) -> T:
        self.calls += 1
        return await operation()


class InMemoryMovementRepository:
    def __init__(self, *movements: Movement) -> None:
        self.movements: list[Movement] = list(movements)

    async def search(self, query: MovementQuery) -> list[Movement]:
        found = [m for m in self.movements if m.user_id == query.user_id]
        if query.counted_in is not None:
            # Replaces the date bounds, like the Mongo adapter.
            found = [m for m in found if m.type == "income" and m.counts_in == query.counted_in]
        else:
            if query.date_from is not None:
                found = [m for m in found if m.occurred_on >= query.date_from]
            if query.date_to is not None:
                found = [m for m in found if m.occurred_on <= query.date_to]
            if query.type is not None:
                found = [m for m in found if m.type == query.type]
        if query.category_id is not None:
            found = [m for m in found if m.category_id == query.category_id]
        if query.pocket_id is not None:
            found = [m for m in found if m.pocket_id == query.pocket_id]
        if query.source_id is not None:
            found = [
                m
                for m in found
                if m.source.id == query.source_id
                or (m.destination is not None and m.destination.id == query.source_id)
            ]
        found.sort(key=lambda m: (m.occurred_on, m.created_at), reverse=True)
        return found[: query.limit]

    async def find(self, user_id: UUID, movement_id: str) -> Movement | None:
        return next(
            (m for m in self.movements if m.id == movement_id and m.user_id == user_id),
            None,
        )

    async def save(self, movement: Movement) -> None:
        self.movements = [m for m in self.movements if m.id != movement.id]
        self.movements.append(movement)

    async def delete(self, user_id: UUID, movement_id: str) -> None:
        self.movements = [
            m for m in self.movements if not (m.id == movement_id and m.user_id == user_id)
        ]

    def _in_range(self, user_id: UUID, date_from: str, date_to: str) -> list[Movement]:
        return [
            m
            for m in self.movements
            if m.user_id == user_id and date_from <= m.occurred_on <= date_to
        ]

    async def totals(self, user_id: UUID, date_from: str, date_to: str) -> MovementTotals:
        def effective_on(m: Movement) -> str:
            # An income marked `counts_in` counts on the first day of that month.
            if m.type == "income" and m.counts_in is not None:
                return f"{m.counts_in}-01"
            return m.occurred_on

        found = [
            m
            for m in self.movements
            if m.user_id == user_id and date_from <= effective_on(m) <= date_to
        ]
        return MovementTotals(
            expense_total=sum(m.amount for m in found if m.type == "expense"),
            income_total=sum(m.amount for m in found if m.type == "income"),
            count=len(found),
        )

    async def spend_by_category(
        self, user_id: UUID, date_from: str, date_to: str
    ) -> list[CategorySpend]:
        buckets: dict[str | None, list[Movement]] = {}
        for movement in self._in_range(user_id, date_from, date_to):
            if movement.type != "expense":
                continue
            buckets.setdefault(movement.category_id, []).append(movement)
        spends = [
            CategorySpend(
                category_id=category_id,
                spent=sum(m.amount for m in items),
                count=len(items),
            )
            for category_id, items in buckets.items()
        ]
        return sorted(spends, key=lambda s: s.spent, reverse=True)

    async def spend_by_pocket(
        self,
        user_id: UUID,
        date_from: str | None,
        date_to: str | None,
        pocket_ids: list[str] | None = None,
    ) -> list[PocketSpend]:
        buckets: dict[str, list[Movement]] = {}
        for m in self.movements:
            if m.user_id != user_id or m.type != "expense" or m.pocket_id is None:
                continue
            if date_from is not None and m.occurred_on < date_from:
                continue
            if date_to is not None and m.occurred_on > date_to:
                continue
            if pocket_ids is not None and m.pocket_id not in pocket_ids:
                continue
            buckets.setdefault(m.pocket_id, []).append(m)
        spends = [
            PocketSpend(pocket_id=pid, spent=sum(m.amount for m in items), count=len(items))
            for pid, items in buckets.items()
        ]
        return sorted(spends, key=lambda s: s.spent, reverse=True)

    async def spend_by_account(
        self, user_id: UUID, date_from: str, date_to: str
    ) -> list[AccountSpend]:
        buckets: dict[str, list[Movement]] = {}
        for m in self._in_range(user_id, date_from, date_to):
            if m.type == "expense" and m.source.type == "account":
                buckets.setdefault(m.source.id, []).append(m)
        spends = [
            AccountSpend(account_id=aid, spent=sum(m.amount for m in items), count=len(items))
            for aid, items in buckets.items()
        ]
        return sorted(spends, key=lambda s: s.spent, reverse=True)

    async def spend_by_day(self, user_id: UUID, date_from: str, date_to: str) -> list[DaySpend]:
        buckets: dict[str, list[Movement]] = {}
        for movement in self._in_range(user_id, date_from, date_to):
            if movement.type != "expense":
                continue
            buckets.setdefault(movement.occurred_on, []).append(movement)
        return [
            DaySpend(day=day, spent=sum(m.amount for m in items), count=len(items))
            for day, items in sorted(buckets.items())
        ]

    async def goal_funds(self, user_id: UUID) -> list[GoalFunds]:
        """Transfers into a pocket minus transfers out, like the real aggregation."""
        saved: dict[str, int] = {}
        first_in: dict[str, str] = {}
        for m in sorted(self.movements, key=lambda m: m.occurred_on):
            if m.user_id != user_id or m.type != "transfer" or m.destination is None:
                continue
            if m.destination.type == "goal":
                saved[m.destination.id] = saved.get(m.destination.id, 0) + m.amount
                first_in.setdefault(m.destination.id, m.occurred_on)
            if m.source.type == "goal":
                saved[m.source.id] = saved.get(m.source.id, 0) - m.amount
        return [
            GoalFunds(goal_id=goal_id, saved=total, first_in_on=first_in.get(goal_id))
            for goal_id, total in saved.items()
        ]


class FakeSourceLedger:
    """Tracks positions per source so tests can assert the cash-basis outcome.

    Mirrors the real adapter's translation: an account moves by the delta, a card
    moves by its opposite (less debt when your position improves).
    """

    def __init__(
        self, *, accounts: dict[str, int] | None = None, cards: dict[str, int] | None = None
    ) -> None:
        self.accounts: dict[str, int] = dict(accounts or {})
        self.cards: dict[str, int] = dict(cards or {})
        self.currency = CURRENCY
        # How many deltas were applied — lets a test assert that an edit which
        # moved no money wrote nothing.
        self.applied = 0

    async def find(self, user_id: UUID, ref: SourceRef) -> SourceSnapshot | None:
        pool = self.accounts if ref.type == "account" else self.cards
        if ref.id not in pool:
            return None
        return SourceSnapshot(ref=ref, type=ref.type, currency=self.currency)

    async def apply_delta(self, user_id: UUID, ref: SourceRef, delta: int) -> None:
        self.applied += 1
        if ref.type == "account":
            self.accounts[ref.id] += delta
        else:
            self.cards[ref.id] -= delta


class FakeCategoryLookup:
    def __init__(self, *, expense: set[str] | None = None, income: set[str] | None = None) -> None:
        self.expense = expense or {"mercado", "cafe"}
        self.income = income or {"salario"}

    async def exists(self, user_id: UUID, category_id: str, flow: str) -> bool:
        pool = self.income if flow == "income" else self.expense
        return category_id in pool


class FakePocketLookup:
    """`{pocket_id: account_id}` for one user's pockets — anything else is unknown, which
    is also how the real lookup answers for another user's pocket."""

    def __init__(self, pockets: dict[str, str] | None = None) -> None:
        self.pockets = dict(pockets or {})

    async def account_of(self, user_id: UUID, pocket_id: str) -> str | None:
        return self.pockets.get(pocket_id)


class InMemoryIdempotencyStore:
    def __init__(self) -> None:
        self.keys: dict[tuple[str, str], str] = {}

    async def find(self, user_id: UUID, key: str) -> str | None:
        return self.keys.get((str(user_id), key))

    async def reserve(self, user_id: UUID, key: str, movement_id: str) -> None:
        slot = (str(user_id), key)
        if slot in self.keys:
            raise IdempotencyConflictError(key)
        self.keys[slot] = movement_id


def new_user_id() -> UUID:
    return uuid4()
