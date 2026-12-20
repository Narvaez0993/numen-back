from typing import Protocol
from uuid import UUID


class TimezoneReader(Protocol):
    """Outbound port: the IANA zone a person's calendar runs on.

    A charge is due "on the 5th" where its owner lives, not where the server does.
    Always answers with a zone — the product's default when the person is unknown
    or never reported one.
    """

    async def timezone_of(self, user_id: UUID) -> str: ...
