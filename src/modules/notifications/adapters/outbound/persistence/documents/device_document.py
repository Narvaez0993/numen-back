from datetime import UTC, datetime
from typing import ClassVar
from uuid import uuid4

import pymongo
from beanie import Document
from pydantic import Field
from pymongo import IndexModel


class DeviceDocument(Document):
    id: str = Field(default_factory=lambda: str(uuid4()))  # type: ignore[assignment]
    user_id: str
    token: str
    platform: str
    utc_offset_minutes: int = 0
    registered_at: datetime = Field(default_factory=lambda: datetime.now(UTC))

    class Settings:
        name = "notification_devices"
        indexes: ClassVar[list[IndexModel]] = [
            # A token is one phone: registering it again moves it, never duplicates it.
            IndexModel([("token", pymongo.ASCENDING)], name="ux_token", unique=True),
            IndexModel([("user_id", pymongo.ASCENDING)], name="ix_user"),
        ]
