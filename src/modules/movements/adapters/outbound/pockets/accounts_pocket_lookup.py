from dataclasses import dataclass
from uuid import UUID

from src.modules.accounts.application.ports.pocket_repository import PocketRepository


@dataclass
class AccountsPocketLookup:
    """`PocketLookup` backed by the accounts module.

    Reads through accounts' *port*, tenant-scoped: a pocket id that exists but belongs to
    someone else answers `None`, exactly like one that does not exist.
    """

    pocket_repository: PocketRepository

    async def account_of(self, user_id: UUID, pocket_id: str) -> str | None:
        pocket = await self.pocket_repository.find(user_id, pocket_id)
        return None if pocket is None else pocket.account_id
