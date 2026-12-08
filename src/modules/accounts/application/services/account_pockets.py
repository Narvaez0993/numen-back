from dataclasses import dataclass
from uuid import UUID

from src.modules.accounts.application.ports.account_repository import AccountRepository
from src.modules.accounts.application.ports.pocket_repository import PocketRepository
from src.modules.accounts.application.ports.pocket_spend_reader import PocketSpendReader
from src.modules.accounts.domain.entities.account import Account
from src.modules.accounts.domain.entities.pocket import Pocket
from src.modules.accounts.domain.errors import AccountNotFoundError
from src.modules.accounts.domain.pocket_balance import free_money, pocket_balance


@dataclass(frozen=True)
class AccountPockets:
    """One account split into its pockets, as of this read."""

    account: Account
    pockets: list[Pocket]
    spent: dict[str, int]

    def balance_of(self, pocket: Pocket) -> int:
        return pocket_balance(allocated=pocket.allocated, spent=self.spent.get(pocket.id, 0))

    @property
    def free(self) -> int:
        return free_money(
            account_balance=self.account.balance,
            balances=[self.balance_of(pocket) for pocket in self.pockets],
        )


@dataclass
class AccountPocketsLoader:
    """Reads an account with its pockets and what they spent — the one picture that
    creating a pocket and moving money have to validate against, so both refuse exactly
    the same things (the same reason `MovementReferences` is shared by create and update).
    """

    account_repository: AccountRepository
    pocket_repository: PocketRepository
    spend_reader: PocketSpendReader

    async def for_account(self, user_id: UUID, account_id: str) -> AccountPockets:
        account = await self.account_repository.find(user_id, account_id)
        if account is None:
            raise AccountNotFoundError()
        pockets = await self.pocket_repository.list_by_account(user_id, account_id)
        spent = await self.spend_reader.spent_by_pocket(user_id, [p.id for p in pockets])
        return AccountPockets(account=account, pockets=pockets, spent=spent)
