from pydantic import BaseModel

from src.modules.loans.domain.entities.loan import Loan, LoanKind, PrepaymentMode


class PrepaymentDTO(BaseModel):
    id: str
    on: str
    amount: float
    mode: PrepaymentMode


class LoanDTO(BaseModel):
    id: str
    name: str
    bank: str
    kind: LoanKind
    rate_ea: float
    inflation_ea: float
    balance: float
    as_of: str
    payment: float
    insurance: float
    pay_day: int
    extra_monthly: float
    adjusted_on: str | None
    prepayments: list[PrepaymentDTO]
    remind: str

    @classmethod
    def build(cls, loan: Loan) -> "LoanDTO":
        return cls(
            id=loan.id,
            name=loan.name,
            bank=loan.bank,
            kind=loan.kind,
            rate_ea=loan.rate_ea,
            inflation_ea=loan.inflation_ea,
            balance=loan.balance,
            as_of=loan.as_of,
            payment=loan.payment,
            insurance=loan.insurance,
            pay_day=loan.pay_day,
            extra_monthly=loan.extra_monthly,
            adjusted_on=loan.adjusted_on,
            prepayments=[
                PrepaymentDTO(id=p.id, on=p.on, amount=p.amount, mode=p.mode)
                for p in loan.prepayments
            ],
            remind=loan.remind,
        )


class LoansDTO(BaseModel):
    loans: list[LoanDTO]
