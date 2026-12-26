from dataclasses import dataclass

from src.modules.assistant.adapters.outbound.actions.routing_action_executor import unsupported
from src.modules.assistant.application.ports.action_executor import ActionCommand
from src.modules.budgets.application.dto.budget_commands import (
    CreateBudgetInputDTO,
    DeleteBudgetInputDTO,
    UpdateBudgetInputDTO,
)
from src.modules.budgets.application.use_cases.create_budget import CreateBudgetUseCase
from src.modules.budgets.application.use_cases.delete_budget import DeleteBudgetUseCase
from src.modules.budgets.application.use_cases.update_budget import UpdateBudgetUseCase


@dataclass
class BudgetActions:
    """Spending caps. `set` is create-or-change: the draft carries the id of the cap
    that was already there, when there was one."""

    create_budget: CreateBudgetUseCase
    update_budget: UpdateBudgetUseCase
    delete_budget: DeleteBudgetUseCase

    async def run(self, command: ActionCommand) -> str | None:
        p = command.payload
        if command.action == "set":
            if command.target_id is not None:
                updated = await self.update_budget.execute(
                    UpdateBudgetInputDTO(
                        user_id=command.user_id,
                        today=command.today,
                        budget_id=command.target_id,
                        target=p["target"],
                    )
                )
                return updated.id
            created = await self.create_budget.execute(
                CreateBudgetInputDTO(
                    user_id=command.user_id,
                    tier=command.tier,
                    today=command.today,
                    scope=p["scope"],
                    category_id=p.get("category_id"),
                    pocket_id=p.get("pocket_id"),
                    account_id=p.get("account_id"),
                    target=p["target"],
                )
            )
            return created.id
        if command.action == "remove":
            await self.delete_budget.execute(
                DeleteBudgetInputDTO(user_id=command.user_id, budget_id=command.target_id or "")
            )
            return None
        raise unsupported(command)
