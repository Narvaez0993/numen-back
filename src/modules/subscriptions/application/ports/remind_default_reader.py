from typing import Protocol
from uuid import UUID


class RemindDefaultReader(Protocol):
    """Outbound port: the notice a person chose for reminders in general.

    A new subscription that does not say when to be reminded takes it. Who keeps
    that preference is not this module's business.
    """

    async def default_remind(self, user_id: UUID) -> str: ...
