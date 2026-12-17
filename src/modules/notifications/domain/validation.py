"""Field rules for a device registration and for the reminder settings."""

from typing import cast

from src.modules.notifications.domain.entities.device import (
    ALLOWED_PLATFORMS,
    MAX_TOKEN_LENGTH,
    MAX_UTC_OFFSET_MINUTES,
    MIN_UTC_OFFSET_MINUTES,
    Platform,
)
from src.modules.notifications.domain.errors import (
    InvalidDeviceError,
    InvalidNotificationSettingsError,
)
from src.shared.domain.remind import ALLOWED_REMINDS, Remind


def ensure_token(raw: str) -> str:
    token = raw.strip()
    if not token or len(token) > MAX_TOKEN_LENGTH:
        raise InvalidDeviceError(f"Token must be 1-{MAX_TOKEN_LENGTH} characters")
    return token


def ensure_platform(raw: str) -> Platform:
    if raw not in ALLOWED_PLATFORMS:
        raise InvalidDeviceError(f"Invalid platform: {raw}")
    return cast(Platform, raw)


def ensure_utc_offset(minutes: int) -> int:
    if not MIN_UTC_OFFSET_MINUTES <= minutes <= MAX_UTC_OFFSET_MINUTES:
        raise InvalidDeviceError("UTC offset is out of range")
    return minutes


def ensure_hour(hour: int) -> int:
    if not 0 <= hour <= 23:
        raise InvalidNotificationSettingsError("Hour must be between 0 and 23")
    return hour


def ensure_remind(raw: str) -> Remind:
    if raw not in ALLOWED_REMINDS:
        raise InvalidNotificationSettingsError(f"Invalid remind: {raw}")
    return cast(Remind, raw)
