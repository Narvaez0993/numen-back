from typing import ClassVar

from src.shared.domain.errors import NotFoundError, ValidationError


class LoanNotFoundError(NotFoundError):
    code: ClassVar[str] = "loans.not_found"

    def __init__(self) -> None:
        super().__init__("Loan not found")


class InvalidLoanError(ValidationError):
    code: ClassVar[str] = "loans.invalid"
