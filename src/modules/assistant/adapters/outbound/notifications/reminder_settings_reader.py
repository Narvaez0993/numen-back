from dataclasses import dataclass
from uuid import UUID

from src.modules.assistant.application.ports.reminder_settings_reader import (
    ReminderSettingsView,
)
from src.modules.notifications.application.dto.notifications import GetSettingsInputDTO
from src.modules.notifications.application.use_cases.get_settings import GetSettingsUseCase


@dataclass
class NotificationsReminderSettingsReader:
    """`ReminderSettingsReader` backed by notifications, through its use case — so
    someone who never saved anything reads as that module's own defaults."""

    get_settings: GetSettingsUseCase

    async def settings(self, user_id: UUID) -> ReminderSettingsView:
        output = await self.get_settings.execute(GetSettingsInputDTO(user_id=user_id))
        return ReminderSettingsView(
            enabled=output.enabled,
            hour=output.hour,
            default_remind=output.default_remind,
        )
