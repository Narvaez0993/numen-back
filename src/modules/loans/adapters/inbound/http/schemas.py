from typing import Literal

from pydantic import BaseModel, Field

from src.modules.loans.domain.entities.loan import (
    MAX_BANK_LENGTH,
    MAX_NAME_LENGTH,
    MAX_PREPAYMENTS,
)
from src.shared.domain.remind import Remind

# Amounts are in the minor unit of the user's currency, which the server owns: no
# request body carries a currency.


class PrepaymentBody(BaseModel):
    id: str = Field(min_length=1, max_length=64)
    on: str
    amount: float = Field(gt=0)
    mode: Literal["term", "payment"]


class LoanRequest(BaseModel):
    """The whole loan. Create and update take the same body: an update is the loan as
    it stands after a prepayment, an adjustment to the bank's balance or an edit."""

    name: str = Field(min_length=1, max_length=MAX_NAME_LENGTH)
    bank: str = Field(default="", max_length=MAX_BANK_LENGTH)
    """Optional: the app no longer asks for it when a loan is created."""
    kind: Literal["fixed", "uvr"]
    rate_ea: float = Field(gt=0, lt=1)
    inflation_ea: float = Field(default=0, ge=0, lt=1)
    balance: float = Field(ge=0)
    as_of: str
    payment: float = Field(gt=0)
    insurance: float = Field(default=0, ge=0)
    pay_day: int = Field(ge=1, le=31)
    extra_monthly: float = Field(default=0, ge=0)
    adjusted_on: str | None = None
    prepayments: list[PrepaymentBody] = Field(default_factory=list, max_length=MAX_PREPAYMENTS)
    remind: Remind | None = None
    """How far ahead the monthly payment is announced. Absent keeps what the loan
    already has (the day before on a new one)."""


class LoanResponse(LoanRequest):
    id: str
    remind: Remind


class LoansResponse(BaseModel):
    loans: list[LoanResponse]
