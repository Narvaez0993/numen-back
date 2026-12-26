from dataclasses import dataclass

from src.modules.assistant.adapters.outbound.actions.routing_action_executor import unsupported
from src.modules.assistant.application.ports.action_executor import ActionCommand
from src.modules.movements.application.dto.movement_commands import (
    DeleteMovementInputDTO,
    UpdateMovementInputDTO,
)
from src.modules.movements.application.use_cases.delete_movement import DeleteMovementUseCase
from src.modules.movements.application.use_cases.update_movement import UpdateMovementUseCase


@dataclass
class MovementActions:
    """Correcting or removing a movement that already exists. Registering a new one
    stays with the capture drafts."""

    update_movement: UpdateMovementUseCase
    delete_movement: DeleteMovementUseCase

    async def run(self, command: ActionCommand) -> str | None:
        p = command.payload
        target = command.target_id or ""
        if command.action == "update":
            updated = await self.update_movement.execute(
                UpdateMovementInputDTO(
                    user_id=command.user_id,
                    movement_id=target,
                    description=p.get("description"),
                    amount=p.get("amount"),
                    source_type=p.get("source_type") if p.get("source_id") else None,
                    source_id=p.get("source_id"),
                    category_id=p.get("category_id"),
                    occurred_on=p.get("occurred_on"),
                )
            )
            return updated.id
        if command.action == "delete":
            await self.delete_movement.execute(
                DeleteMovementInputDTO(user_id=command.user_id, movement_id=target)
            )
            return None
        raise unsupported(command)
