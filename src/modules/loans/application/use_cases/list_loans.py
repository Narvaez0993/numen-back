from dataclasses import dataclass

from src.modules.loans.application.dto.loan import LoanDTO, LoansDTO
from src.modules.loans.application.dto.loan_commands import ListLoansInputDTO
from src.modules.loans.application.ports.loan_repository import LoanRepository


@dataclass
class ListLoansUseCase:
    """Every loan the person keeps, oldest first so the list never reshuffles."""

    loan_repository: LoanRepository

    async def execute(self, input_dto: ListLoansInputDTO) -> LoansDTO:
        loans = await self.loan_repository.list_by_user(input_dto.user_id)
        ordered = sorted(loans, key=lambda loan: loan.created_at)
        return LoansDTO(loans=[LoanDTO.build(loan) for loan in ordered])
