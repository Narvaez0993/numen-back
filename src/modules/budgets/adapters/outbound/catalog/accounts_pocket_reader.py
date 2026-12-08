from dataclasses import dataclass
from uuid import UUID

from src.modules.accounts.application.ports.pocket_repository import PocketRepository


@dataclass
class AccountsPocketReader:
    """`PocketReader` backed by the accounts module, through its repository port.

    Tenant-scoped like every read there: someone else's pocket answers exactly as a pocket
    that does not exist. The user's pockets are one indexed read (bounded by what a person
    sets aside), filtered here instead of one lookup per id.
    """

    pocket_repository: PocketRepository

    async def accounts_of(self, user_id: UUID, pocket_ids: list[str]) -> dict[str, str]:
        if not pocket_ids:
            return {}
        wanted = set(pocket_ids)
        pockets = await self.pocket_repository.list_by_user(user_id)
        return {p.id: p.account_id for p in pockets if p.id in wanted}
