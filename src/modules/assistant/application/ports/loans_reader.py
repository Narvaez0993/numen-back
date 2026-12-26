from dataclasses import dataclass
from typing import Protocol
from uuid import UUID


@dataclass(frozen=True)
class LoanView:
    """A bank loan as the agent talks about it. Amounts in minor units, rounded:
    a loan is kept with fractions and nobody quotes the cents of a mortgage.

    `balance` is the last figure known to be true, on `as_of` — not what is owed
    today. The schedule that moves it lives in the app, so the agent says the date
    instead of pretending to know today's number.
    """

    id: str
    name: str
    bank: str
    kind: str
    """`fixed` | `uvr`."""
    balance: int
    as_of: str
    payment: int
    """What goes to the loan each month, insurance apart."""
    insurance: int
    monthly_payment: int
    """What leaves the account each month: the payment plus its insurance."""
    extra_monthly: int
    """What the person adds on top every month by choice, if anything."""
    pay_day: int
    rate_ea: float
    """Effective annual rate, as a fraction (0.12 = 12 %)."""
    inflation_ea: float
    remind: str


@dataclass(frozen=True)
class LoansView:
    loans: tuple[LoanView, ...]
    balance_total: int
    monthly_payment_total: int


class LoansReader(Protocol):
    async def snapshot(self, user_id: UUID) -> LoansView: ...
