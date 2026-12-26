from dataclasses import dataclass
from typing import Any

from src.modules.assistant.adapters.outbound.actions.routing_action_executor import unsupported
from src.modules.assistant.application.ports.action_executor import ActionCommand
from src.modules.loans.application.dto.loan import LoanDTO
from src.modules.loans.application.dto.loan_commands import (
    CreateLoanInputDTO,
    DeleteLoanInputDTO,
    ListLoansInputDTO,
    UpdateLoanInputDTO,
)
from src.modules.loans.application.use_cases.create_loan import CreateLoanUseCase
from src.modules.loans.application.use_cases.delete_loan import DeleteLoanUseCase
from src.modules.loans.application.use_cases.list_loans import ListLoansUseCase
from src.modules.loans.application.use_cases.update_loan import UpdateLoanUseCase
from src.modules.loans.domain.errors import LoanNotFoundError

_EDITABLE = (
    "name",
    "bank",
    "rate_ea",
    "inflation_ea",
    "payment",
    "insurance",
    "pay_day",
    "extra_monthly",
)


@dataclass
class LoanActions:
    """Bank loans. The module stores a loan whole (its PUT takes the full picture),
    so an edit reads the loan as it stands and lays the changes over it.

    What is NOT here on purpose: recording a one-off extra payment. That needs the
    amortization schedule (what is owed today, what the payment becomes), which
    lives in the app; redoing that arithmetic here would be a second copy of a rule.
    """

    list_loans: ListLoansUseCase
    create_loan: CreateLoanUseCase
    update_loan: UpdateLoanUseCase
    delete_loan: DeleteLoanUseCase

    async def run(self, command: ActionCommand) -> str | None:
        p = command.payload
        target = command.target_id or ""
        if command.action == "create":
            created = await self.create_loan.execute(
                CreateLoanInputDTO(
                    user_id=command.user_id,
                    name=p["name"],
                    bank=p.get("bank") or "",
                    kind=p.get("kind") or "fixed",
                    rate_ea=p["rate_ea"],
                    inflation_ea=p.get("inflation_ea") or 0,
                    balance=p["balance"],
                    # The figure the person gave is today's, so the plan starts today.
                    as_of=command.today,
                    payment=p["payment"],
                    insurance=p.get("insurance") or 0,
                    pay_day=p["pay_day"],
                    extra_monthly=p.get("extra_monthly") or 0,
                    remind=p.get("remind"),
                )
            )
            return created.id
        if command.action == "delete":
            await self.delete_loan.execute(
                DeleteLoanInputDTO(user_id=command.user_id, loan_id=target)
            )
            return None

        current = await self._current(command, target)
        changes: dict[str, Any]
        if command.action == "update":
            changes = {name: p[name] for name in _EDITABLE if p.get(name) is not None}
        elif command.action == "adjust_balance":
            # The bank's figure wins: the plan starts again from it, today.
            changes = {
                "balance": p["balance"],
                "as_of": command.today,
                "adjusted_on": command.today,
            }
        else:
            raise unsupported(command)
        updated = await self.update_loan.execute(
            UpdateLoanInputDTO(
                **{**current.model_dump(exclude={"id", "remind"}), **changes},
                user_id=command.user_id,
                loan_id=target,
                remind=p.get("remind") if command.action == "update" else None,
            )
        )
        return updated.id

    async def _current(self, command: ActionCommand, loan_id: str) -> LoanDTO:
        listed = await self.list_loans.execute(ListLoansInputDTO(user_id=command.user_id))
        current = next((loan for loan in listed.loans if loan.id == loan_id), None)
        if current is None:
            raise LoanNotFoundError()
        return current
