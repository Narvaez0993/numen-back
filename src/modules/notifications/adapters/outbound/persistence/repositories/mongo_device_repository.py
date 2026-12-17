from typing import Any
from uuid import UUID, uuid4

from src.modules.notifications.adapters.outbound.persistence.documents.device_document import (
    DeviceDocument,
)
from src.modules.notifications.adapters.outbound.persistence.mappers.notification_mappers import (
    DeviceMapper,
)
from src.modules.notifications.domain.entities.device import Device


class MongoDeviceRepository:
    """Beanie/Mongo implementation of `DeviceRepository`."""

    async def upsert(self, device: Device) -> None:
        # One atomic write keyed by the token, so two registrations racing for the
        # same phone end as one document owned by whoever wrote last.
        collection: Any = DeviceDocument.get_pymongo_collection()
        await collection.update_one(
            {"token": device.token},
            {
                "$set": {
                    "user_id": str(device.user_id),
                    "platform": device.platform,
                    "utc_offset_minutes": device.utc_offset_minutes,
                    "registered_at": device.registered_at,
                },
                "$setOnInsert": {"_id": str(uuid4())},
            },
            upsert=True,
        )

    async def list_by_user(self, user_id: UUID) -> list[Device]:
        docs = await DeviceDocument.find({"user_id": str(user_id)}).to_list()
        return [DeviceMapper.to_domain(doc) for doc in docs]

    async def delete(self, user_id: UUID, token: str) -> None:
        collection: Any = DeviceDocument.get_pymongo_collection()
        await collection.delete_one({"token": token, "user_id": str(user_id)})

    async def delete_token(self, token: str) -> None:
        collection: Any = DeviceDocument.get_pymongo_collection()
        await collection.delete_one({"token": token})
