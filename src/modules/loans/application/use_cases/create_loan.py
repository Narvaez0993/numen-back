from dataclasses import dataclass
from datetime import UTC, datetime

from src.modules.loans.application.dto.loan import LoanDTO
from src.modules.loans.application.dto.loan_commands import CreateLoanInputDTO
from src.modules.loans.application.ports.loan_repository import LoanRepository
from src.modules.loans.application.use_cases._fields import checked_fields
from src.modules.loans.domain.entities.loan import Loan
from src.modules.loans.domain.errors import InvalidLoanError

# Nobody carries this many loans; it stops a client stuck in a retry loop.
MAX_LOANS = 20


@dataclass
class CreateLoanUseCase:
    loan_repository: LoanRepository

    async def execute(self, input_dto: CreateLoanInputDTO) -> LoanDTO:
        fields = checked_fields(input_dto)
        existing = await self.loan_repository.list_by_user(input_dto.user_id)
        if len(existing) >= MAX_LOANS:
            raise InvalidLoanError("Too many loans")
        loan = Loan.create(user_id=input_dto.user_id, created_at=datetime.now(UTC), **fields)
        await self.loan_repository.save(loan)
        return LoanDTO.build(loan)
