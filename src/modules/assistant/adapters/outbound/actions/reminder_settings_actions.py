from dataclasses import dataclass

from src.modules.assistant.adapters.outbound.actions.routing_action_executor import unsupported
from src.modules.assistant.application.ports.action_executor import ActionCommand
from src.modules.notifications.application.dto.notifications import (
    GetSettingsInputDTO,
    UpdateSettingsInputDTO,
)
from src.modules.notifications.application.use_cases.get_settings import GetSettingsUseCase
from src.modules.notifications.application.use_cases.update_settings import (
    UpdateSettingsUseCase,
)


@dataclass
class ReminderSettingsActions:
    """Payment-reminder settings. The module saves them whole, so a change is laid
    over what the person has today."""

    get_settings: GetSettingsUseCase
    update_settings: UpdateSettingsUseCase

    async def run(self, command: ActionCommand) -> str | None:
        if command.action != "update":
            raise unsupported(command)
        p = command.payload
        current = await self.get_settings.execute(GetSettingsInputDTO(user_id=command.user_id))
        await self.update_settings.execute(
            UpdateSettingsInputDTO(
                user_id=command.user_id,
                enabled=current.enabled if p.get("enabled") is None else p["enabled"],
                hour=current.hour if p.get("hour") is None else p["hour"],
                default_remind=p.get("default_remind") or current.default_remind,
            )
        )
        return None
