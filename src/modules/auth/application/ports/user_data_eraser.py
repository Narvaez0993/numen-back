from typing import Protocol
from uuid import UUID


class UserDataEraser(Protocol):
    """Outbound port: removes the user and everything stored under their id.

    It spans every module's data, so the implementation lives in the composition root.
    """

    async def erase(self, user_id: UUID) -> None: ...
