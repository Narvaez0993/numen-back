from dataclasses import dataclass
from uuid import UUID

from src.modules.accounts.application.ports.account_repository import AccountRepository


@dataclass
class AccountsAccountReader:
    """`AccountReader` backed by the accounts module, through its repository port.

    Money accounts only (that is all `AccountRepository` holds — cards have their own
    repository), which is exactly what a spending cap can watch.
    """

    account_repository: AccountRepository

    async def existing(self, user_id: UUID, account_ids: list[str]) -> set[str]:
        if not account_ids:
            return set()
        wanted = set(account_ids)
        accounts = await self.account_repository.list_by_user(user_id)
        return {a.id for a in accounts if a.id in wanted}
