from dataclasses import dataclass

from src.modules.notifications.application.dto.notifications import (
    NotificationSettingsDTO,
    UpdateSettingsInputDTO,
)
from src.modules.notifications.application.ports.settings_repository import SettingsRepository
from src.modules.notifications.domain.entities.notification_settings import (
    NotificationSettings,
)
from src.modules.notifications.domain.validation import ensure_hour, ensure_remind


@dataclass
class UpdateSettingsUseCase:
    """Stores what the person chose. Whether today's reminder already went out is
    not theirs to edit, so it survives the save."""

    settings_repository: SettingsRepository

    async def execute(self, input_dto: UpdateSettingsInputDTO) -> NotificationSettingsDTO:
        current = await self.settings_repository.find(
            input_dto.user_id
        ) or NotificationSettings.default(input_dto.user_id)
        updated = current.with_changes(
            enabled=input_dto.enabled,
            hour=ensure_hour(input_dto.hour),
            default_remind=ensure_remind(input_dto.default_remind),
        )
        await self.settings_repository.save(updated)
        return NotificationSettingsDTO.build(updated)
