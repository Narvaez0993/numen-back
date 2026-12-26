"""The week's rules — what «Tu semana» may claim, each one measured.

- **The loose big expense**: the top day's biggest expense is named; when it alone
  weighs `TOP_MOVEMENT_SHARE` of the week or more, the week is also told without it.
- **«Ya está hecho»**: a cap where ONE expense is `ONE_OFF_SHARE` of the month's spend
  or more (the month's big grocery run) is not projected — its pace is that single
  purchase, not a habit, and a "runs out on the 9th" would be a false alarm.
- **Per day, until the money must last**: what is free in the accounts, minus the
  charges still to come, over the days left — until the end of this month, or of the
  next one when an income already arrived marked for it (`counts_in`).
"""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Final

from src.modules.assistant.application.ports.movements_reader import MovementRowView
from src.modules.assistant.application.ports.subscriptions_reader import UpcomingChargeView
from src.modules.assistant.domain.periods import (
    days_between,
    month_bounds,
    round_to_nice_down,
    shift_month,
    weekday_index,
)

TOP_MOVEMENT_SHARE: Final[float] = 0.30
ONE_OFF_SHARE: Final[float] = 0.60


def by_weekday(rows: Sequence[MovementRowView]) -> tuple[int, ...]:
    """The week's expenses per day, Monday first."""
    totals = [0] * 7
    for row in rows:
        if row.type == "expense":
            totals[weekday_index(row.occurred_on)] += row.amount
    return tuple(totals)


def top_day(days: Sequence[int]) -> int:
    """The heaviest day; ties go to the earlier one."""
    return max(range(len(days)), key=lambda i: (days[i], -i))


@dataclass(frozen=True)
class TopMovement:
    label: str
    amount: int
    more: int
    """The other expenses of that same day."""


def top_movement(rows: Sequence[MovementRowView], day: int) -> TopMovement | None:
    """The biggest expense of weekday `day` (ties: the latest typed)."""
    that_day = [r for r in rows if r.type == "expense" and weekday_index(r.occurred_on) == day]
    if not that_day:
        return None
    biggest = max(that_day, key=lambda r: (r.amount, r.occurred_on, r.id))
    return TopMovement(
        label=biggest.description.strip(), amount=biggest.amount, more=len(that_day) - 1
    )


def without_top(week_total: int, movement: TopMovement | None) -> int | None:
    """The week told without its loose big expense — only when that one expense
    weighs `TOP_MOVEMENT_SHARE` of the week or more."""
    if movement is None or week_total <= 0:
        return None
    if movement.amount < TOP_MOVEMENT_SHARE * week_total:
        return None
    return week_total - movement.amount


def is_one_off(month_spent: int, scope_rows: Sequence[MovementRowView]) -> bool:
    """A cap whose month is mostly ONE expense."""
    if month_spent <= 0 or not scope_rows:
        return False
    return max(r.amount for r in scope_rows) >= ONE_OFF_SHARE * month_spent


def money_horizon(today: str, month_incomes: Sequence[MovementRowView]) -> str:
    """The last day the free money has to cover: the end of this month, or of the
    next one if an income of this month is marked as next month's (`counts_in`) —
    the salary that came early already belongs to the month after."""
    month = today[:7]
    following = shift_month(month, 1)
    early = any(r.type == "income" and r.counts_in == following for r in month_incomes)
    return month_bounds(following if early else month)[1]


def per_day_budget(
    free_balance: int, charges: Sequence[UpcomingChargeView], today: str, until: str
) -> int:
    """`(free - charges due until `until`) / days left`, today included, floored at 0:
    a negative "per day" is not a thing. Rounded down to a figure a person says out loud
    ($68.132 → $68.000): a little under is the safe side of a daily allowance."""
    # A charge with no amount (a reminder only) reserves nothing.
    due = sum(c.amount or 0 for c in charges if c.due_on <= until)
    days_left = days_between(today, until)
    return round_to_nice_down(max(0, (free_balance - due) // days_left))
