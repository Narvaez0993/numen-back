"""Field rules for a loan, shared by create and update."""

from datetime import date
from typing import cast

from src.modules.loans.domain.entities.loan import (
    MAX_AMOUNT,
    MAX_BANK_LENGTH,
    MAX_NAME_LENGTH,
    MAX_PREPAYMENTS,
    Prepayment,
)
from src.modules.loans.domain.errors import InvalidLoanError
from src.shared.domain.remind import ALLOWED_REMINDS, Remind


def ensure_text(raw: str, limit: int, what: str) -> str:
    text = " ".join(raw.split())
    if not text or len(text) > limit:
        raise InvalidLoanError(f"{what} must be 1-{limit} characters")
    return text


def ensure_name(raw: str) -> str:
    return ensure_text(raw, MAX_NAME_LENGTH, "Loan name")


def ensure_bank(raw: str) -> str:
    """The bank is optional: empty is a loan whose bank nobody said."""
    bank = " ".join(raw.split())
    if len(bank) > MAX_BANK_LENGTH:
        raise InvalidLoanError(f"Bank must be at most {MAX_BANK_LENGTH} characters")
    return bank


def ensure_day(raw: str, what: str) -> str:
    try:
        return date.fromisoformat(raw).isoformat()
    except ValueError as exc:
        raise InvalidLoanError(f"{what} must be a YYYY-MM-DD date") from exc


def ensure_amount(value: float, what: str, *, zero: bool = False) -> float:
    low_ok = value >= 0 if zero else value > 0
    if not (low_ok and value <= MAX_AMOUNT):
        raise InvalidLoanError(f"{what} is not a valid amount")
    return value


def ensure_rate(value: float, what: str, *, zero: bool = False) -> float:
    """A yearly rate as a fraction. 100 % a year is not a loan anyone tracks here, and
    it catches the common slip of sending 11.2 for 11,2 %."""
    low_ok = value >= 0 if zero else value > 0
    if not (low_ok and value < 1):
        raise InvalidLoanError(f"{what} must be a yearly rate between 0 and 1")
    return value


def ensure_pay_day(value: int) -> int:
    if not 1 <= value <= 31:
        raise InvalidLoanError("Pay day must be a day of the month")
    return value


def ensure_prepayments(items: tuple[Prepayment, ...]) -> tuple[Prepayment, ...]:
    if len(items) > MAX_PREPAYMENTS:
        raise InvalidLoanError("Too many prepayments")
    for item in items:
        ensure_day(item.on, "Prepayment day")
        ensure_amount(item.amount, "Prepayment")
    return items


def ensure_remind(raw: str) -> Remind:
    if raw not in ALLOWED_REMINDS:
        raise InvalidLoanError(f"Invalid remind: {raw}")
    return cast(Remind, raw)
