from dataclasses import dataclass

from src.modules.assistant.adapters.outbound.actions.routing_action_executor import unsupported
from src.modules.assistant.application.ports.action_executor import ActionCommand
from src.modules.categories.application.dto.create_category import CreateCategoryInputDTO
from src.modules.categories.application.dto.delete_category import DeleteCategoryInputDTO
from src.modules.categories.application.dto.update_category import UpdateCategoryInputDTO
from src.modules.categories.application.use_cases.create_category import CreateCategoryUseCase
from src.modules.categories.application.use_cases.delete_category import DeleteCategoryUseCase
from src.modules.categories.application.use_cases.update_category import UpdateCategoryUseCase

# What the manual form starts from. The person can restyle it on the Categorías
# screen; a chat sentence rarely names an icon.
DEFAULT_ICON = "tag"
DEFAULT_COLOR = "neutral"


@dataclass
class CategoryActions:
    create_category: CreateCategoryUseCase
    update_category: UpdateCategoryUseCase
    delete_category: DeleteCategoryUseCase

    async def run(self, command: ActionCommand) -> str | None:
        p = command.payload
        target = command.target_id or ""
        if command.action == "create":
            created = await self.create_category.execute(
                CreateCategoryInputDTO(
                    user_id=command.user_id,
                    tier=command.tier,
                    name=p["name"],
                    icon=DEFAULT_ICON,
                    color=p.get("color") or DEFAULT_COLOR,
                    flow=p["flow"],
                )
            )
            return created.id
        if command.action == "update":
            updated = await self.update_category.execute(
                UpdateCategoryInputDTO(
                    user_id=command.user_id,
                    category_id=target,
                    name=p.get("name"),
                    color=p.get("color"),
                )
            )
            return updated.id
        if command.action == "delete":
            await self.delete_category.execute(
                DeleteCategoryInputDTO(user_id=command.user_id, category_id=target)
            )
            return None
        raise unsupported(command)
