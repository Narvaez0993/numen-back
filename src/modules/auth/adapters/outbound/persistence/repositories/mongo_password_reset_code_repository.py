from uuid import UUID

from src.modules.auth.adapters.outbound.persistence.documents.password_reset_code_document import (
    PasswordResetCodeDocument,
)
from src.modules.auth.adapters.outbound.persistence.mappers.password_reset_code_mapper import (
    PasswordResetCodeMapper,
)
from src.modules.auth.domain.entities.email_verification_code import EmailVerificationCode


class MongoPasswordResetCodeRepository:
    """Beanie/Mongo store of password-reset codes, behind the verification-code port.

    One active reset code per user (enforced by a unique index on `user_id`); saving
    replaces the current one.
    """

    async def find_active_by_user(self, user_id: UUID) -> EmailVerificationCode | None:
        doc = await PasswordResetCodeDocument.find_one(
            PasswordResetCodeDocument.user_id == str(user_id)
        )
        return PasswordResetCodeMapper.to_domain(doc) if doc else None

    async def save(self, code: EmailVerificationCode) -> None:
        existing = await PasswordResetCodeDocument.find_one(
            PasswordResetCodeDocument.user_id == str(code.user_id)
        )
        if existing is None:
            await PasswordResetCodeMapper.to_document(code).insert()
            return

        existing.code = code.code
        existing.expires_at = code.expires_at
        existing.attempts = code.attempts
        existing.resend_available_at = code.resend_available_at
        existing.created_at = code.created_at
        await existing.save()

    async def delete_by_user(self, user_id: UUID) -> None:
        existing = await PasswordResetCodeDocument.find_one(
            PasswordResetCodeDocument.user_id == str(user_id)
        )
        if existing is not None:
            await existing.delete()
