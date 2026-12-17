from dataclasses import dataclass
from uuid import UUID

from src.modules.notifications.application.dto.notifications import GetSettingsInputDTO
from src.modules.notifications.application.use_cases.get_settings import GetSettingsUseCase


@dataclass
class NotificationsRemindDefaultReader:
    """`RemindDefaultReader` backed by the notifications module: the default lives
    with the rest of the person's reminder settings, and falls back there too."""

    get_settings: GetSettingsUseCase

    async def default_remind(self, user_id: UUID) -> str:
        settings = await self.get_settings.execute(GetSettingsInputDTO(user_id=user_id))
        return settings.default_remind
