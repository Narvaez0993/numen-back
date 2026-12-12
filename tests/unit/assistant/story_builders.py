"""Builders for the stories' tests: movements one by one, and the summaries and
day-by-day views derived FROM them — so a test's numbers always agree with each
other the way the real readers' do."""

from collections.abc import Iterable, Sequence
from itertools import count

from src.modules.assistant.application.ports.categories_reader import CategoryView
from src.modules.assistant.application.ports.movements_reader import (
    CategorySpendView,
    DaySpendView,
    MovementRowView,
    PeriodSummaryView,
)
from src.modules.assistant.domain.periods import month_bounds

_ids = count(1)

CATEGORIES: tuple[CategoryView, ...] = (
    CategoryView(id="mercado", name="Mercado", flow="expense", icon="shopping-cart"),
    CategoryView(id="domi", name="Domicilios", flow="expense", icon="truck"),
    CategoryView(id="transporte", name="Transporte", flow="expense", icon="car"),
    CategoryView(id="comida", name="Comida fuera", flow="expense", icon="tools-kitchen-2"),
    CategoryView(id="cafe", name="Café", flow="expense", icon="coffee"),
    CategoryView(id="subs", name="Suscripciones", flow="expense", icon="refresh"),
    CategoryView(id="hogar", name="Hogar", flow="expense", icon="home-2"),
    CategoryView(id="otros", name="Otros", flow="expense", icon="dots"),
    CategoryView(id="salario", name="Salario", flow="income", icon="cash"),
)
NAMES = {c.id: c.name for c in CATEGORIES}


def row(
    day: str,
    amount: int,
    description: str = "Compra",
    category_id: str | None = "mercado",
    *,
    type: str = "expense",
    subscription_id: str | None = None,
    source_type: str = "account",
    source_id: str = "acc-nequi",
    pocket_id: str | None = None,
    counts_in: str | None = None,
) -> MovementRowView:
    return MovementRowView(
        id=f"mov-{next(_ids)}",
        type=type,
        amount=amount,
        description=description,
        category_id=category_id,
        occurred_on=day,
        subscription_id=subscription_id,
        source_type=source_type,
        source_id=source_id,
        pocket_id=pocket_id,
        counts_in=counts_in,
    )


def repeat(
    days: Iterable[str], amount: int, description: str, category_id: str | None
) -> list[MovementRowView]:
    return [row(d, amount, description, category_id) for d in days]


def summary_of(
    rows: Sequence[MovementRowView],
    date_from: str,
    date_to: str,
    *,
    income: int = 0,
    extra_count: int = 0,
) -> PeriodSummaryView:
    """What `MovementsReader.summary` would answer for these expenses (plus an
    income total and any non-expense movements the test wants counted)."""
    inside = [r for r in rows if date_from <= r.occurred_on <= date_to and r.type == "expense"]
    spent: dict[str | None, int] = {}
    counts: dict[str | None, int] = {}
    for r in inside:
        spent[r.category_id] = spent.get(r.category_id, 0) + r.amount
        counts[r.category_id] = counts.get(r.category_id, 0) + 1
    by_category = tuple(
        CategorySpendView(category_id=cid, spent=spent[cid], count=counts[cid])
        for cid in sorted(spent, key=lambda c: -spent[c])
    )
    return PeriodSummaryView(
        date_from=date_from,
        date_to=date_to,
        expense_total=sum(spent.values()),
        income_total=income,
        count=len(inside) + extra_count + (1 if income else 0),
        by_category=by_category,
    )


def month_summary(
    rows: Sequence[MovementRowView], period: str, *, income: int = 0
) -> PeriodSummaryView:
    return summary_of(rows, *month_bounds(period), income=income)


def empty_month(period: str) -> PeriodSummaryView:
    first, last = month_bounds(period)
    return PeriodSummaryView(
        date_from=first, date_to=last, expense_total=0, income_total=0, count=0, by_category=()
    )


def days_of(rows: Sequence[MovementRowView]) -> tuple[DaySpendView, ...]:
    spent: dict[str, int] = {}
    counts: dict[str, int] = {}
    for r in rows:
        if r.type == "expense":
            spent[r.occurred_on] = spent.get(r.occurred_on, 0) + r.amount
            counts[r.occurred_on] = counts.get(r.occurred_on, 0) + 1
    return tuple(DaySpendView(day=d, spent=spent[d], count=counts[d]) for d in sorted(spent))


def in_month(rows: Sequence[MovementRowView], period: str) -> list[MovementRowView]:
    return [r for r in rows if r.occurred_on.startswith(period)]


def every_day(period: str, step: int = 1, start: int = 1) -> list[str]:
    _, last = month_bounds(period)
    return [f"{period}-{d:02d}" for d in range(start, int(last[8:]) + 1, step)]


class RowsMovementsReader:
    """A `MovementsReader` over a list of rows: summary, days and listing all derive
    from the same movements, like the real one. `income_by_month` adds incomes the
    rows do not carry."""

    def __init__(
        self,
        rows: Sequence[MovementRowView],
        income_by_month: dict[str, int] | None = None,
    ) -> None:
        self.rows = list(rows)
        self.income_by_month = income_by_month or {}
        self.list_calls: list[tuple[str, str, str | None]] = []

    async def summary(self, user_id: object, date_from: str, date_to: str) -> PeriodSummaryView:
        income = sum(
            amount
            for month, amount in self.income_by_month.items()
            if date_from <= f"{month}-01" <= date_to
        )
        return summary_of(self.rows, date_from, date_to, income=income)

    async def spend_by_day(
        self, user_id: object, date_from: str, date_to: str
    ) -> tuple[DaySpendView, ...]:
        return days_of([r for r in self.rows if date_from <= r.occurred_on <= date_to])

    async def list(
        self, user_id: object, date_from: str, date_to: str, type: str | None = None
    ) -> tuple[MovementRowView, ...]:
        self.list_calls.append((date_from, date_to, type))
        found = [
            r
            for r in self.rows
            if date_from <= r.occurred_on <= date_to and (type is None or r.type == type)
        ]
        return tuple(sorted(found, key=lambda r: r.occurred_on, reverse=True))
