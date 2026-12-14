from datetime import datetime
from typing import Annotated
from uuid import uuid4

from beanie import Document, Indexed
from pydantic import Field


class PasswordResetCodeDocument(Document):
    """Same shape as an email-verification code, in its own collection so a reset
    request never overwrites a pending sign-up confirmation (or the other way round)."""

    id: str = Field(default_factory=lambda: str(uuid4()))  # type: ignore[assignment]
    user_id: Annotated[str, Indexed(unique=True)]
    code: str
    expires_at: datetime
    attempts: int = 0
    resend_available_at: datetime
    created_at: datetime

    class Settings:
        name = "password_reset_codes"
