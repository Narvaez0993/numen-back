from dataclasses import dataclass

from src.modules.assistant.adapters.outbound.actions.routing_action_executor import unsupported
from src.modules.assistant.application.ports.action_executor import ActionCommand
from src.modules.goals.application.dto.goal_commands import (
    CreateGoalInputDTO,
    DeleteGoalInputDTO,
    MoveFundsInputDTO,
    UpdateGoalInputDTO,
)
from src.modules.goals.application.use_cases.contribute import ContributeUseCase
from src.modules.goals.application.use_cases.create_goal import CreateGoalUseCase
from src.modules.goals.application.use_cases.delete_goal import DeleteGoalUseCase
from src.modules.goals.application.use_cases.update_goal import UpdateGoalUseCase
from src.modules.goals.application.use_cases.withdraw import WithdrawUseCase


@dataclass
class GoalActions:
    create_goal: CreateGoalUseCase
    update_goal: UpdateGoalUseCase
    delete_goal: DeleteGoalUseCase
    contribute: ContributeUseCase
    withdraw: WithdrawUseCase

    async def run(self, command: ActionCommand) -> str | None:
        p = command.payload
        target = command.target_id or ""
        if command.action == "create":
            created = await self.create_goal.execute(
                CreateGoalInputDTO(
                    user_id=command.user_id,
                    tier=command.tier,
                    currency=command.currency,
                    today=command.today,
                    name=p["name"],
                    target=p["target"],
                    target_date=p.get("target_date"),
                )
            )
            return created.id
        if command.action in ("update", "archive", "reopen"):
            updated = await self.update_goal.execute(
                UpdateGoalInputDTO(
                    user_id=command.user_id,
                    tier=command.tier,
                    goal_id=target,
                    today=command.today,
                    name=p.get("name"),
                    target=p.get("target"),
                    target_date=p.get("target_date"),
                    clear_target_date="target_date" in p and p["target_date"] is None,
                    archived=None if command.action == "update" else command.action == "archive",
                )
            )
            return updated.id
        if command.action in ("contribute", "withdraw"):
            move = self.contribute if command.action == "contribute" else self.withdraw
            moved = await move.execute(
                MoveFundsInputDTO(
                    user_id=command.user_id,
                    currency=command.currency,
                    today=command.today,
                    goal_id=target,
                    account_id=p["account_id"],
                    amount=p["amount"],
                )
            )
            return moved.id
        if command.action == "delete":
            await self.delete_goal.execute(
                DeleteGoalInputDTO(user_id=command.user_id, goal_id=target)
            )
            return None
        raise unsupported(command)
