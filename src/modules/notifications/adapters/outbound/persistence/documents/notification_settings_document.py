from typing import ClassVar
from uuid import uuid4

import pymongo
from beanie import Document
from pydantic import Field
from pymongo import IndexModel


class NotificationSettingsDocument(Document):
    id: str = Field(default_factory=lambda: str(uuid4()))  # type: ignore[assignment]
    user_id: str
    enabled: bool = False
    hour: int = 8
    default_remind: str = "day_before"
    # The person's local date of the last reminder sent: the job's idempotency mark.
    last_sent_on: str | None = None

    class Settings:
        name = "notification_settings"
        indexes: ClassVar[list[IndexModel]] = [
            IndexModel([("user_id", pymongo.ASCENDING)], name="ux_user", unique=True),
            # The hourly sweep reads only those who turned reminders on.
            IndexModel([("enabled", pymongo.ASCENDING)], name="ix_enabled"),
        ]
