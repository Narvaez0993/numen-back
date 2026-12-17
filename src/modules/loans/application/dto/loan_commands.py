from uuid import UUID

from pydantic import BaseModel

from src.modules.loans.application.dto.loan import PrepaymentDTO
from src.modules.loans.domain.entities.loan import LoanKind


class ListLoansInputDTO(BaseModel):
    user_id: UUID


class LoanFieldsDTO(BaseModel):
    """Everything a loan is made of. Create and update carry the same shape: an
    update is the loan as it stands after a prepayment, an adjustment or an edit."""

    user_id: UUID
    name: str
    bank: str = ""
    kind: LoanKind
    rate_ea: float
    inflation_ea: float = 0
    balance: float
    as_of: str
    payment: float
    insurance: float = 0
    pay_day: int
    extra_monthly: float = 0
    adjusted_on: str | None = None
    prepayments: list[PrepaymentDTO] = []
    remind: str | None = None
    """`None` leaves the notice as it is (the day before on a new loan)."""


class CreateLoanInputDTO(LoanFieldsDTO):
    pass


class UpdateLoanInputDTO(LoanFieldsDTO):
    loan_id: str


class DeleteLoanInputDTO(BaseModel):
    user_id: UUID
    loan_id: str
