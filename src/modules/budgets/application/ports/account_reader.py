from typing import Protocol
from uuid import UUID


class AccountReader(Protocol):
    """Outbound port: which of these accounts exist for this user?

    Only money accounts (debit, cash): a cap watches spending *out of* an account, and a
    card's charges are a different flow.
    """

    async def existing(self, user_id: UUID, account_ids: list[str]) -> set[str]: ...
