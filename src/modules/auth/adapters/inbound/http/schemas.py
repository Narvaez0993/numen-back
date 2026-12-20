from datetime import datetime

from pydantic import BaseModel, EmailStr, Field


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8)
    # Optional: the name is collected after email verification and set via
    # PATCH /auth/me.
    display_name: str = Field(default="", max_length=80)
    language: str | None = Field(default=None, max_length=8)
    currency: str | None = Field(default=None, max_length=8)
    """The device's language and currency. Both fall back when unsupported: the app
    is global-first and the client knows its region better than the server does."""


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1)


class VerifyEmailRequest(BaseModel):
    email: EmailStr
    code: str = Field(min_length=1, max_length=12)


class ResendCodeRequest(BaseModel):
    email: EmailStr


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class ResetPasswordRequest(BaseModel):
    email: EmailStr
    code: str = Field(min_length=1, max_length=12)
    new_password: str = Field(min_length=8)


class DeleteAccountRequest(BaseModel):
    password: str = Field(min_length=1)


class RefreshRequest(BaseModel):
    refresh_token: str = Field(min_length=1)


class LogoutRequest(BaseModel):
    refresh_token: str = Field(min_length=1)


class PendingVerificationResponse(BaseModel):
    user_id: str
    email: str
    display_name: str
    tier: str
    email_verified: bool


class AuthResponse(BaseModel):
    user_id: str
    email: str
    display_name: str
    tier: str
    language: str
    currency: str
    theme: str
    access_token: str
    refresh_token: str


class CurrentUserResponse(BaseModel):
    user_id: str
    email: str
    display_name: str
    tier: str
    email_verified: bool
    created_at: datetime
    """Account birthday, ISO-8601 UTC. Perfil says "contigo desde marzo" with it."""
    language: str
    currency: str
    theme: str
    objective: str | None
    """`gastos` | `ahorrar` | `deudas` — what the user came for. `null` if skipped."""
    timezone: str
    """IANA zone the server uses for this user's calendar ("America/Bogota")."""


class UpdateMeRequest(BaseModel):
    display_name: str = Field(min_length=1, max_length=80)


class UpdatePreferencesRequest(BaseModel):
    """Partial: omitted fields keep their stored value."""

    language: str | None = Field(default=None, max_length=8)
    currency: str | None = Field(default=None, max_length=3)
    theme: str | None = Field(default=None, max_length=8)
    objective: str | None = Field(default=None, max_length=16)
    timezone: str | None = Field(default=None, max_length=64)
    """IANA name; anything that is not a real zone is a 422."""
