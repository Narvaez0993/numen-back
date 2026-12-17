from typing import Any
from uuid import UUID, uuid4

from src.modules.notifications.adapters.outbound.persistence.documents.notification_settings_document import (  # noqa: E501
    NotificationSettingsDocument,
)
from src.modules.notifications.adapters.outbound.persistence.mappers.notification_mappers import (
    NotificationSettingsMapper,
)
from src.modules.notifications.domain.entities.notification_settings import (
    NotificationSettings,
)


class MongoSettingsRepository:
    """Beanie/Mongo implementation of `SettingsRepository`.

    Writes are field-scoped on purpose: saving the person's choices and marking a
    reminder as sent touch different fields, so neither can undo the other.
    """

    async def find(self, user_id: UUID) -> NotificationSettings | None:
        doc = await NotificationSettingsDocument.find_one({"user_id": str(user_id)})
        return NotificationSettingsMapper.to_domain(doc) if doc else None

    async def save(self, settings: NotificationSettings) -> None:
        collection: Any = NotificationSettingsDocument.get_pymongo_collection()
        await collection.update_one(
            {"user_id": str(settings.user_id)},
            {
                "$set": {
                    "enabled": settings.enabled,
                    "hour": settings.hour,
                    "default_remind": settings.default_remind,
                },
                "$setOnInsert": {"_id": str(uuid4()), "last_sent_on": None},
            },
            upsert=True,
        )

    async def list_enabled(self) -> list[NotificationSettings]:
        docs = await NotificationSettingsDocument.find({"enabled": True}).to_list()
        return [NotificationSettingsMapper.to_domain(doc) for doc in docs]

    async def mark_sent(self, user_id: UUID, sent_on: str) -> None:
        collection: Any = NotificationSettingsDocument.get_pymongo_collection()
        await collection.update_one({"user_id": str(user_id)}, {"$set": {"last_sent_on": sent_on}})
