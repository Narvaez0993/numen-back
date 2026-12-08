from dataclasses import dataclass, replace
from datetime import datetime
from uuid import UUID, uuid4

from src.modules.accounts.domain.entities.account import MAX_AMOUNT, MAX_NAME_LENGTH

# Same bound as the account's name: a pocket is named in the same breath as the account
# it splits (`DeDondeSale` lists them nested), and a longer label would not fit there.
MAX_POCKET_NAME_LENGTH = MAX_NAME_LENGTH
MAX_POCKET_ALLOCATED = MAX_AMOUNT


@dataclass(frozen=True)
class Pocket:
    """A slice of an account's money that the user set aside **inside the app**.

    It is bookkeeping, not banking: the bank still shows one balance, and `Account.balance`
    keeps being that balance. Creating, moving money into or out of a pocket and deleting
    it never touch `Account.balance` — nothing happens at the bank — which is what lets it
    be a partition and not a second ledger that could drift from the first.

    `allocated` is the total the user **put in**. What the pocket has left is *derived*:
    `allocated - spent`, where `spent` is the sum of the expenses that carry this pocket's
    id (see `pocket_balance`). Storing a balance would be one more number to keep in step
    with every expense, edit and delete of a movement; deriving it means it cannot be wrong
    for longer than one read.

    Pockets belong to accounts (debit or cash) only. A card holds debt, not money, so there
    is nothing on a card to set aside.
    """

    id: str
    user_id: UUID
    account_id: str
    name: str
    allocated: int
    """Total put into the pocket, `>= 0`, in the minor unit of the account's currency."""
    created_at: datetime

    @classmethod
    def create(
        cls,
        *,
        user_id: UUID,
        account_id: str,
        name: str,
        allocated: int,
        created_at: datetime,
    ) -> "Pocket":
        return cls(
            id=str(uuid4()),
            user_id=user_id,
            account_id=account_id,
            name=name,
            allocated=allocated,
            created_at=created_at,
        )

    def with_updates(self, *, name: str | None = None, move: int = 0) -> "Pocket":
        """A renamed pocket and/or one that received (`move > 0`) or gave back
        (`move < 0`) money. The bounds of a move depend on the account, so they are
        checked by the use case before this is called."""
        return replace(
            self,
            name=self.name if name is None else name,
            allocated=self.allocated + move,
        )
