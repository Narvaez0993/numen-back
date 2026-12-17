from typing import ClassVar

from src.shared.domain.errors import ValidationError


class InvalidNotificationSettingsError(ValidationError):
    code: ClassVar[str] = "notifications.invalid_settings"


class InvalidDeviceError(ValidationError):
    code: ClassVar[str] = "notifications.invalid_device"
