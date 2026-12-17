from dataclasses import dataclass
from uuid import UUID

from src.modules.loans.application.dto.loan_commands import ListLoansInputDTO
from src.modules.loans.application.use_cases.list_loans import ListLoansUseCase
from src.modules.notifications.domain.due_payments import LoanTerms


@dataclass
class LoansTermsReader:
    """`LoanTermsReader` backed by the loans module, through its use case."""

    list_loans: ListLoansUseCase

    async def loans(self, user_id: UUID) -> list[LoanTerms]:
        output = await self.list_loans.execute(ListLoansInputDTO(user_id=user_id))
        return [
            LoanTerms(
                name=loan.name,
                # What leaves the account that day: the insurance rides with the payment.
                monthly_payment=loan.payment + loan.insurance,
                balance=loan.balance,
                pay_day=loan.pay_day,
                remind=loan.remind,
            )
            for loan in output.loans
        ]
