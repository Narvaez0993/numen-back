from dataclasses import dataclass, replace
from datetime import datetime
from typing import Literal
from uuid import UUID, uuid4

from src.shared.domain.remind import DEFAULT_REMIND, Remind

MAX_NAME_LENGTH = 40
MAX_BANK_LENGTH = 40
# Sanity bound for money in minor units, same as the rest of the app.
MAX_AMOUNT = 10**15
# A loan keeps every payment made ahead of schedule; nobody makes this many.
MAX_PREPAYMENTS = 500

LoanKind = Literal["fixed", "uvr"]
PrepaymentMode = Literal["term", "payment"]


@dataclass(frozen=True)
class Prepayment:
    """A payment to the principal, beyond the monthly one."""

    id: str
    on: str
    amount: float
    mode: PrepaymentMode
    """What the bank was told to do with it: finish sooner, or pay less each month."""


@dataclass(frozen=True)
class Loan:
    """A loan the person keeps track of: a mortgage, a car, a credit line.

    What is stored is the last figure known to be true (`balance` on `as_of`) and the
    terms that move it. What is owed *today*, the schedule and the end date are not
    here on purpose: they follow from these by arithmetic, so a stored copy could only
    drift. `adjusted_on` is the last day the person matched the balance to the bank's.

    Amounts are in the minor unit of the user's currency. They are not integers: the
    payment that ends a loan on time rarely is, and rounding it would move the end.
    """

    id: str
    user_id: UUID
    name: str
    bank: str
    kind: LoanKind
    rate_ea: float
    """Yearly effective rate: 0.112 is 11,2 % E.A. On a UVR loan, the points over it."""
    inflation_ea: float
    """UVR only: the yearly inflation the plan assumes. 0 on a fixed loan."""
    balance: float
    as_of: str
    payment: float
    """What goes to the loan each month, insurance apart."""
    insurance: float
    """Rides inside the monthly payment and never lowers the debt."""
    pay_day: int
    extra_monthly: float
    adjusted_on: str | None
    prepayments: tuple[Prepayment, ...]
    created_at: datetime
    remind: Remind = DEFAULT_REMIND
    """How far ahead the reminder announces the monthly payment."""

    @classmethod
    def create(cls, *, user_id: UUID, created_at: datetime, **fields: object) -> "Loan":
        return cls(id=str(uuid4()), user_id=user_id, created_at=created_at, **fields)  # type: ignore[arg-type]

    def with_changes(self, **changes: object) -> "Loan":
        """A patched copy. Frozen on purpose: an edit produces a new value."""
        return replace(self, **changes)  # type: ignore[arg-type]
