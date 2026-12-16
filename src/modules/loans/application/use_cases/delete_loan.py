from dataclasses import dataclass

from src.modules.loans.application.dto.loan_commands import DeleteLoanInputDTO
from src.modules.loans.application.ports.loan_repository import LoanRepository
from src.modules.loans.domain.errors import LoanNotFoundError


@dataclass
class DeleteLoanUseCase:
    """Forgets a loan. Nothing in Movimientos pointed at it, so nothing else moves."""

    loan_repository: LoanRepository

    async def execute(self, input_dto: DeleteLoanInputDTO) -> None:
        loan = await self.loan_repository.find(input_dto.user_id, input_dto.loan_id)
        if loan is None:
            raise LoanNotFoundError()
        await self.loan_repository.delete(input_dto.user_id, input_dto.loan_id)
