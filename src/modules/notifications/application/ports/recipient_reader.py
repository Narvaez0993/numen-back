from dataclasses import dataclass
from typing import Protocol
from uuid import UUID


@dataclass(frozen=True)
class Recipient:
    language: str
    currency: str


class RecipientReader(Protocol):
    """Outbound port: how to address a person (their language and their currency).
    `None` when the account no longer exists."""

    async def find(self, user_id: UUID) -> Recipient | None: ...
