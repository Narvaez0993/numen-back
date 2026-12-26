"""Which payments a reminder talks about on a given day — pure functions.

A payment is mentioned twice at most: once ahead of time, as far ahead as its
`remind` says, and once on the day itself. The day-of mention does not depend on
`remind`: "did it charge you?" is worth asking even for something nobody wanted
advance notice of.
"""

import calendar
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import Literal

from src.shared.domain.money import is_supported_currency, minor_unit_exponent
from src.shared.domain.remind import LEAD_DAYS

PaymentKind = Literal["subscription", "loan"]

# The furthest a reminder looks ahead: the longest lead there is.
MAX_LEAD_DAYS = max(LEAD_DAYS.values())


@dataclass(frozen=True)
class SubscriptionSchedule:
    """A running subscription and the days it charges within the window asked for."""

    name: str
    amount: int | None
    """`None`: the person did not say how much — it is still worth reminding."""
    currency: str
    remind: str
    charge_dates: tuple[str, ...]


@dataclass(frozen=True)
class LoanTerms:
    """What a reminder needs from a loan. Amounts in minor units, not integers."""

    name: str
    monthly_payment: float
    """Everything that leaves the account that day: the payment plus its insurance."""
    balance: float
    pay_day: int
    remind: str


@dataclass(frozen=True)
class DueItem:
    name: str
    amount: int | None
    currency: str
    days_ahead: int
    """0 is today; otherwise the lead its `remind` asked for."""
    kind: PaymentKind


def notice_days(remind: str) -> tuple[int, ...]:
    """How many days ahead a payment is mentioned: always on its day, plus its lead."""
    lead = LEAD_DAYS.get(remind, 0)
    return (0, lead) if lead > 0 else (0,)


def loan_pays_on(pay_day: int, day: date) -> bool:
    """Whether `day` is the loan's payment day that month. It clamps like a
    subscription does: a loan paid on the 31st is paid on the 30th in April."""
    return day.day == min(pay_day, calendar.monthrange(day.year, day.month)[1])


def whole_units(amount: float, currency: str) -> int:
    """A loan's fractional amount as minor units of a whole currency unit: nobody
    wants the cents of a mortgage payment in a notification."""
    exponent = minor_unit_exponent(currency) if is_supported_currency(currency) else 0
    major = (Decimal(str(amount)).scaleb(-exponent)).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
    return int(major.scaleb(exponent))


def due_items(
    today: date,
    subscriptions: list[SubscriptionSchedule],
    loans: list[LoanTerms],
    currency: str,
) -> list[DueItem]:
    """Everything worth mentioning today, soonest first. `currency` is the person's
    own, which is what a loan is kept in."""
    items: list[DueItem] = []
    for subscription in subscriptions:
        for days in notice_days(subscription.remind):
            if (today + timedelta(days=days)).isoformat() in subscription.charge_dates:
                items.append(
                    DueItem(
                        name=subscription.name,
                        amount=subscription.amount,
                        currency=subscription.currency,
                        days_ahead=days,
                        kind="subscription",
                    )
                )
    for loan in loans:
        # A loan that is paid off has nothing left to remind about.
        if loan.balance <= 0:
            continue
        for days in notice_days(loan.remind):
            if loan_pays_on(loan.pay_day, today + timedelta(days=days)):
                items.append(
                    DueItem(
                        name=loan.name,
                        amount=whole_units(loan.monthly_payment, currency),
                        currency=currency,
                        days_ahead=days,
                        kind="loan",
                    )
                )
    return sorted(items, key=lambda item: item.days_ahead)
