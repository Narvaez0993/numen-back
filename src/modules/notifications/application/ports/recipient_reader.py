from dataclasses import dataclass
from typing import Protocol
from uuid import UUID


@dataclass(frozen=True)
class Recipient:
    language: str
    currency: str
    timezone: str | None = None
    """The IANA zone their app reported, or `None` if it never did — then the
    phone's UTC offset is all there is to go by."""


class RecipientReader(Protocol):
    """Outbound port: how to address a person (their language, their currency
    and the time zone they live in).
    `None` when the account no longer exists."""

    async def find(self, user_id: UUID) -> Recipient | None: ...
