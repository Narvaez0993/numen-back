from src.modules.loans.application.dto.loan_commands import LoanFieldsDTO
from src.modules.loans.domain.entities.loan import Prepayment
from src.modules.loans.domain.validation import (
    ensure_amount,
    ensure_bank,
    ensure_day,
    ensure_name,
    ensure_pay_day,
    ensure_prepayments,
    ensure_rate,
    ensure_remind,
)


def checked_fields(input_dto: LoanFieldsDTO) -> dict[str, object]:
    """The loan's fields, validated, ready for the entity. One place for create and
    update so the two can never disagree on what a valid loan is."""
    is_uvr = input_dto.kind == "uvr"
    fields: dict[str, object] = {
        "name": ensure_name(input_dto.name),
        "bank": ensure_bank(input_dto.bank),
        "kind": input_dto.kind,
        "rate_ea": ensure_rate(input_dto.rate_ea, "Rate"),
        # A fixed loan has no inflation to assume: whatever came is dropped.
        "inflation_ea": ensure_rate(input_dto.inflation_ea, "Inflation", zero=True)
        if is_uvr
        else 0.0,
        "balance": ensure_amount(input_dto.balance, "Balance", zero=True),
        "as_of": ensure_day(input_dto.as_of, "Balance day"),
        "payment": ensure_amount(input_dto.payment, "Payment"),
        "insurance": ensure_amount(input_dto.insurance, "Insurance", zero=True),
        "pay_day": ensure_pay_day(input_dto.pay_day),
        "extra_monthly": ensure_amount(input_dto.extra_monthly, "Extra payment", zero=True),
        "adjusted_on": ensure_day(input_dto.adjusted_on, "Adjustment day")
        if input_dto.adjusted_on
        else None,
        "prepayments": ensure_prepayments(
            tuple(
                Prepayment(id=p.id, on=p.on, amount=p.amount, mode=p.mode)
                for p in input_dto.prepayments
            )
        ),
    }
    # Absent means "as it was": the entity's default on create, the stored one on update.
    if input_dto.remind is not None:
        fields["remind"] = ensure_remind(input_dto.remind)
    return fields
