from typing import Protocol
from uuid import UUID


class PocketLookup(Protocol):
    """Outbound port: which account does this pocket belong to?

    Same seam as `SourceLedger` and `CategoryLookup` — movements validates the reference
    without knowing that pockets live in `accounts`. `None` covers both "no such pocket"
    and "not yours": the caller must not be able to tell them apart.
    """

    async def account_of(self, user_id: UUID, pocket_id: str) -> str | None: ...
