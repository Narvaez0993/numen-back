from typing import Protocol
from uuid import UUID


class PocketSpendReader(Protocol):
    """Outbound port: what each pocket has spent, read from wherever movements live.

    A pocket's spending is nothing but the expenses that carry its id, so `accounts`
    declares the one shape it needs and never learns what a movement looks like — the
    same seam `budgets` uses for its `SpendReader`.
    """

    async def spent_by_pocket(self, user_id: UUID, pocket_ids: list[str]) -> dict[str, int]:
        """All-time spending of the given pockets, aggregated in the store. Pockets that
        never spent are simply absent. An empty list answers without reading anything."""
        ...
