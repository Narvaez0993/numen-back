from dataclasses import dataclass
from uuid import UUID

from src.modules.assistant.application.ports.loans_reader import LoansView, LoanView
from src.modules.loans.application.dto.loan_commands import ListLoansInputDTO
from src.modules.loans.application.use_cases.list_loans import ListLoansUseCase


@dataclass
class LoansLoansReader:
    """`LoansReader` backed by the loans module, through its use case."""

    list_loans: ListLoansUseCase

    async def snapshot(self, user_id: UUID) -> LoansView:
        output = await self.list_loans.execute(ListLoansInputDTO(user_id=user_id))
        loans = tuple(
            LoanView(
                id=loan.id,
                name=loan.name,
                bank=loan.bank,
                kind=loan.kind,
                balance=round(loan.balance),
                as_of=loan.as_of,
                payment=round(loan.payment),
                insurance=round(loan.insurance),
                # What leaves the account that day: the insurance rides with the payment.
                monthly_payment=round(loan.payment + loan.insurance),
                extra_monthly=round(loan.extra_monthly),
                pay_day=loan.pay_day,
                rate_ea=loan.rate_ea,
                inflation_ea=loan.inflation_ea,
                remind=loan.remind,
            )
            for loan in output.loans
        )
        return LoansView(
            loans=loans,
            balance_total=sum(loan.balance for loan in loans),
            monthly_payment_total=sum(loan.monthly_payment for loan in loans),
        )
