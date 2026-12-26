from dataclasses import dataclass
from typing import Protocol
from uuid import UUID


@dataclass(frozen=True)
class ReminderSettingsView:
    """What the person chose about payment reminders (Perfil > Avisos de pagos)."""

    enabled: bool
    hour: int
    """The hour of their own day the reminder arrives at (0-23)."""
    default_remind: str
    """The notice a new recurring payment starts with."""


class ReminderSettingsReader(Protocol):
    async def settings(self, user_id: UUID) -> ReminderSettingsView: ...
