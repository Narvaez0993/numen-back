from typing import cast
from uuid import UUID

from src.modules.notifications.adapters.outbound.persistence.documents.device_document import (
    DeviceDocument,
)
from src.modules.notifications.adapters.outbound.persistence.documents.notification_settings_document import (  # noqa: E501
    NotificationSettingsDocument,
)
from src.modules.notifications.domain.entities.device import Device, Platform
from src.modules.notifications.domain.entities.notification_settings import (
    NotificationSettings,
)
from src.shared.domain.remind import as_remind


class DeviceMapper:
    @staticmethod
    def to_domain(doc: DeviceDocument) -> Device:
        return Device(
            token=doc.token,
            user_id=UUID(doc.user_id),
            platform=cast(Platform, doc.platform),
            utc_offset_minutes=doc.utc_offset_minutes,
            registered_at=doc.registered_at,
        )


class NotificationSettingsMapper:
    @staticmethod
    def to_domain(doc: NotificationSettingsDocument) -> NotificationSettings:
        return NotificationSettings(
            user_id=UUID(doc.user_id),
            enabled=doc.enabled,
            hour=doc.hour,
            default_remind=as_remind(doc.default_remind),
            last_sent_on=doc.last_sent_on,
        )
