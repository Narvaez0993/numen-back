from uuid import UUID

from pydantic import BaseModel

from src.modules.movements.application.ports.movement_repository import (
    AccountSpend,
    PocketSpend,
)


class PocketSpendInputDTO(BaseModel):
    """No dates means **all time** — a pocket's balance. `pocket_ids=None` is every
    pocket the user has spent from."""

    user_id: UUID
    pocket_ids: list[str] | None = None
    date_from: str | None = None
    date_to: str | None = None


class PocketSpendDTO(BaseModel):
    pocket_id: str
    spent: int
    count: int

    @classmethod
    def from_domain(cls, spend: PocketSpend) -> "PocketSpendDTO":
        return cls(pocket_id=spend.pocket_id, spent=spend.spent, count=spend.count)


class PocketSpendOutputDTO(BaseModel):
    pockets: list[PocketSpendDTO]


class AccountSpendInputDTO(BaseModel):
    user_id: UUID
    date_from: str
    date_to: str


class AccountSpendDTO(BaseModel):
    account_id: str
    spent: int
    count: int

    @classmethod
    def from_domain(cls, spend: AccountSpend) -> "AccountSpendDTO":
        return cls(account_id=spend.account_id, spent=spend.spent, count=spend.count)


class AccountSpendOutputDTO(BaseModel):
    accounts: list[AccountSpendDTO]
