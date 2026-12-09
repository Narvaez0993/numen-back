from typing import Protocol
from uuid import UUID

from src.modules.accounts.domain.entities.pocket import Pocket


class PocketRepository(Protocol):
    """Outbound port: persistence of `Pocket` (per user)."""

    async def list_by_user(self, user_id: UUID) -> list[Pocket]:
        """Every pocket of the user, oldest first — the overview reads this once and
        groups by account, instead of one query per account."""
        ...

    async def list_by_account(self, user_id: UUID, account_id: str) -> list[Pocket]: ...

    async def find(self, user_id: UUID, pocket_id: str) -> Pocket | None: ...

    async def save(self, pocket: Pocket) -> None: ...

    async def delete(self, user_id: UUID, pocket_id: str) -> None: ...

    async def delete_by_account(self, user_id: UUID, account_id: str) -> None:
        """A pocket cannot outlive the account it partitions."""
        ...
