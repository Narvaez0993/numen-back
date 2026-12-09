from pydantic import BaseModel

from src.modules.accounts.application.dto.pocket import PocketDTO
from src.modules.accounts.domain.entities.account import Account


class AccountDTO(BaseModel):
    """Transport shape of an account. `initial_balance` stays internal: it is a
    reconciliation anchor, not something the client should read or show."""

    id: str
    kind: str
    name: str
    sub: str
    icon: str
    color: str
    currency: str
    balance: int

    @classmethod
    def from_domain(cls, account: Account) -> "AccountDTO":
        return cls(
            id=account.id,
            kind=account.kind,
            name=account.name,
            sub=account.sub,
            icon=account.icon,
            color=account.color,
            currency=account.currency,
            balance=account.balance,
        )


class AccountOverviewDTO(AccountDTO):
    """An account as the overview shows it: split into pockets plus what is left over.

    Lives apart from `AccountDTO` because create and update answer with the bare account —
    they have no business running the pocket aggregation. `free` is
    `balance - Σ (what each pocket still holds)`, derived on every read.
    """

    pockets: list[PocketDTO]
    free: int
