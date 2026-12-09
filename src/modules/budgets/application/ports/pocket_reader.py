from typing import Protocol
from uuid import UUID


class PocketReader(Protocol):
    """Outbound port: which of these pockets exist for this user, and in which account?

    Same shape and reason as `CategoryReader`: a cap on a pocket needs the pocket to be
    real and the caller's, and `budgets` may not import `accounts` to find out. The
    account id comes along because a pocket cap travels with it (the client groups
    pockets by account).
    """

    async def accounts_of(self, user_id: UUID, pocket_ids: list[str]) -> dict[str, str]:
        """`{pocket_id: account_id}` for the ones that exist. A missing key is a pocket
        that does not exist or is not the caller's — the same answer for both."""
        ...
