from dataclasses import dataclass

from src.modules.loans.application.dto.loan import LoanDTO
from src.modules.loans.application.dto.loan_commands import UpdateLoanInputDTO
from src.modules.loans.application.ports.loan_repository import LoanRepository
from src.modules.loans.application.use_cases._fields import checked_fields
from src.modules.loans.domain.errors import LoanNotFoundError


@dataclass
class UpdateLoanUseCase:
    """Stores the loan as it stands after a prepayment, an adjustment to the bank's
    balance or an edit. Only the owner's loan is ever found."""

    loan_repository: LoanRepository

    async def execute(self, input_dto: UpdateLoanInputDTO) -> LoanDTO:
        loan = await self.loan_repository.find(input_dto.user_id, input_dto.loan_id)
        if loan is None:
            raise LoanNotFoundError()
        updated = loan.with_changes(**checked_fields(input_dto))
        await self.loan_repository.save(updated)
        return LoanDTO.build(updated)
