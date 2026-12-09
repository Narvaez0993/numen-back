from datetime import UTC, datetime
from typing import ClassVar
from uuid import uuid4

import pymongo
from beanie import Document
from pydantic import Field
from pymongo import IndexModel


class PocketDocument(Document):
    id: str = Field(default_factory=lambda: str(uuid4()))  # type: ignore[assignment]
    user_id: str
    account_id: str
    name: str
    # Total money put in. What is left is derived from the expenses that carry this
    # pocket's id, never stored here.
    allocated: int
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))

    class Settings:
        name = "pockets"
        # Every read is tenant-scoped: the user's list is the prefix and one account's
        # pockets (to validate a move) are the whole key.
        indexes: ClassVar[list[IndexModel]] = [
            IndexModel(
                [
                    ("user_id", pymongo.ASCENDING),
                    ("account_id", pymongo.ASCENDING),
                    ("created_at", pymongo.ASCENDING),
                ],
                name="ix_user_account_created",
            ),
        ]
