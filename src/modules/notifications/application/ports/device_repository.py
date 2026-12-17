from typing import Protocol
from uuid import UUID

from src.modules.notifications.domain.entities.device import Device


class DeviceRepository(Protocol):
    """Outbound port: the phones that can receive a push."""

    async def upsert(self, device: Device) -> None:
        """Stores it by token. A token already known moves to this person."""
        ...

    async def list_by_user(self, user_id: UUID) -> list[Device]: ...

    async def delete(self, user_id: UUID, token: str) -> None:
        """Only if the token is this person's; anything else is left alone."""
        ...

    async def delete_token(self, token: str) -> None:
        """Whoever holds it: the push service said the token is dead."""
        ...
