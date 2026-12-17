from uuid import UUID

from pydantic import BaseModel

from src.modules.notifications.domain.entities.notification_settings import (
    NotificationSettings,
)


class RegisterDeviceInputDTO(BaseModel):
    user_id: UUID
    token: str
    platform: str
    utc_offset_minutes: int


class UnregisterDeviceInputDTO(BaseModel):
    user_id: UUID
    token: str


class GetSettingsInputDTO(BaseModel):
    user_id: UUID


class UpdateSettingsInputDTO(BaseModel):
    user_id: UUID
    enabled: bool
    hour: int
    default_remind: str


class NotificationSettingsDTO(BaseModel):
    enabled: bool
    hour: int
    default_remind: str

    @classmethod
    def build(cls, settings: NotificationSettings) -> "NotificationSettingsDTO":
        return cls(
            enabled=settings.enabled,
            hour=settings.hour,
            default_remind=settings.default_remind,
        )
