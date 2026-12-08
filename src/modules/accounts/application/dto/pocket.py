from pydantic import BaseModel

from src.modules.accounts.domain.entities.pocket import Pocket
from src.modules.accounts.domain.pocket_balance import pocket_balance


class PocketDTO(BaseModel):
    """A pocket as the client reads it. `spent` is **all-time** and `balance` is
    `allocated - spent`: both derived, neither stored. `balance` goes negative when the
    pocket was overspent."""

    id: str
    account_id: str
    name: str
    allocated: int
    spent: int
    balance: int

    @classmethod
    def build(cls, pocket: Pocket, *, spent: int) -> "PocketDTO":
        return cls(
            id=pocket.id,
            account_id=pocket.account_id,
            name=pocket.name,
            allocated=pocket.allocated,
            spent=spent,
            balance=pocket_balance(allocated=pocket.allocated, spent=spent),
        )
