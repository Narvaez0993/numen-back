from typing import Literal, Protocol

from src.modules.notifications.domain.reminder_message import ReminderMessage

PushOutcome = Literal["sent", "unregistered", "failed"]
"""`unregistered` is the push service saying the token will never work again (the
app was uninstalled, the token rotated), so the device should be forgotten.
`failed` is anything that might work next time."""


class PushSender(Protocol):
    """Outbound port: one push to one device. Never raises: the outcome says it all."""

    async def send(self, token: str, message: ReminderMessage) -> PushOutcome: ...
