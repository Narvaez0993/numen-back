from typing import Protocol
from uuid import UUID

from src.modules.notifications.domain.entities.notification_settings import (
    NotificationSettings,
)


class SettingsRepository(Protocol):
    """Outbound port: each person's reminder settings."""

    async def find(self, user_id: UUID) -> NotificationSettings | None: ...

    async def save(self, settings: NotificationSettings) -> None:
        """What the person chose. Never touches `last_sent_on`."""
        ...

    async def list_enabled(self) -> list[NotificationSettings]:
        """Across every tenant: the reminder job runs for everyone at once."""
        ...

    async def mark_sent(self, user_id: UUID, sent_on: str) -> None: ...
