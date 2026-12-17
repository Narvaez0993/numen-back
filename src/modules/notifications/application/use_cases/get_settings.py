from dataclasses import dataclass

from src.modules.notifications.application.dto.notifications import (
    GetSettingsInputDTO,
    NotificationSettingsDTO,
)
from src.modules.notifications.application.ports.settings_repository import SettingsRepository
from src.modules.notifications.domain.entities.notification_settings import (
    NotificationSettings,
)


@dataclass
class GetSettingsUseCase:
    """The person's reminder settings, or the defaults if they never saved any."""

    settings_repository: SettingsRepository

    async def execute(self, input_dto: GetSettingsInputDTO) -> NotificationSettingsDTO:
        settings = await self.settings_repository.find(input_dto.user_id)
        return NotificationSettingsDTO.build(
            settings or NotificationSettings.default(input_dto.user_id)
        )
