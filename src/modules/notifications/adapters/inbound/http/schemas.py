from typing import Literal

from pydantic import BaseModel, Field

from src.modules.notifications.domain.entities.device import (
    MAX_TOKEN_LENGTH,
    MAX_UTC_OFFSET_MINUTES,
    MIN_UTC_OFFSET_MINUTES,
)
from src.shared.domain.remind import Remind


class RegisterDeviceRequest(BaseModel):
    token: str = Field(min_length=1, max_length=MAX_TOKEN_LENGTH)
    platform: Literal["android", "ios"]
    utc_offset_minutes: int = Field(ge=MIN_UTC_OFFSET_MINUTES, le=MAX_UTC_OFFSET_MINUTES)
    """The phone's offset from UTC right now (Bogotá is -300). It is how the server
    knows when it is the person's chosen hour."""


class NotificationSettingsBody(BaseModel):
    """Read and written with the same shape."""

    enabled: bool
    hour: int = Field(ge=0, le=23)
    """The hour of the person's own day the reminder arrives at."""
    default_remind: Remind
    """The notice a new subscription starts with."""
