from dataclasses import dataclass
from datetime import datetime
from typing import Literal
from uuid import UUID

Platform = Literal["android", "ios"]

ALLOWED_PLATFORMS: frozenset[str] = frozenset({"android", "ios"})
MAX_TOKEN_LENGTH = 4096
# UTC-12:00 to UTC+14:00, the whole range of offsets in use.
MIN_UTC_OFFSET_MINUTES = -720
MAX_UTC_OFFSET_MINUTES = 840


@dataclass(frozen=True)
class Device:
    """A phone that can receive a push, known by the token its platform handed out.

    The token is the identity: it belongs to whoever registered it last, so a phone
    that changes hands (or accounts) stops receiving the previous person's reminders.
    `utc_offset_minutes` is the fallback for what time it is for that person when
    their account carries no time zone yet: the app sends it again whenever it
    registers.
    """

    token: str
    user_id: UUID
    platform: Platform
    utc_offset_minutes: int
    registered_at: datetime
