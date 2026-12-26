from dataclasses import dataclass

from src.modules.assistant.adapters.outbound.actions.routing_action_executor import unsupported
from src.modules.assistant.application.ports.action_executor import ActionCommand
from src.modules.debts.application.dto.debt_commands import (
    DeleteDebtInputDTO,
    ReopenDebtInputDTO,
    UpdateDebtInputDTO,
    WriteOffDebtInputDTO,
)
from src.modules.debts.application.use_cases.delete_debt import DeleteDebtUseCase
from src.modules.debts.application.use_cases.reopen_debt import ReopenDebtUseCase
from src.modules.debts.application.use_cases.update_debt import UpdateDebtUseCase
from src.modules.debts.application.use_cases.write_off_debt import WriteOffDebtUseCase


@dataclass
class DebtActions:
    """Changing a debt that already exists. Opening one and paying one down stay with
    their own capture drafts."""

    update_debt: UpdateDebtUseCase
    delete_debt: DeleteDebtUseCase
    write_off_debt: WriteOffDebtUseCase
    reopen_debt: ReopenDebtUseCase

    async def run(self, command: ActionCommand) -> str | None:
        p = command.payload
        target = command.target_id or ""
        if command.action == "update":
            updated = await self.update_debt.execute(
                UpdateDebtInputDTO(
                    user_id=command.user_id,
                    debt_id=target,
                    today=command.today,
                    amount=p.get("amount"),
                    due_on=p.get("due_on"),
                    clear_due_on="due_on" in p and p["due_on"] is None,
                    note=p.get("note"),
                    clear_note="note" in p and p["note"] is None,
                )
            )
            return updated.id
        if command.action == "delete":
            await self.delete_debt.execute(
                DeleteDebtInputDTO(user_id=command.user_id, debt_id=target)
            )
            return None
        if command.action == "write_off":
            written = await self.write_off_debt.execute(
                WriteOffDebtInputDTO(user_id=command.user_id, debt_id=target, today=command.today)
            )
            return written.id
        if command.action == "reopen":
            reopened = await self.reopen_debt.execute(
                ReopenDebtInputDTO(user_id=command.user_id, debt_id=target, today=command.today)
            )
            return reopened.id
        raise unsupported(command)
