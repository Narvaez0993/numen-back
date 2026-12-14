from uuid import UUID

from src.modules.auth.adapters.outbound.persistence.documents.password_reset_code_document import (
    PasswordResetCodeDocument,
)
from src.modules.auth.domain.entities.email_verification_code import EmailVerificationCode


class PasswordResetCodeMapper:
    @staticmethod
    def to_domain(doc: PasswordResetCodeDocument) -> EmailVerificationCode:
        return EmailVerificationCode(
            user_id=UUID(doc.user_id),
            code=doc.code,
            expires_at=doc.expires_at,
            attempts=doc.attempts,
            resend_available_at=doc.resend_available_at,
            created_at=doc.created_at,
        )

    @staticmethod
    def to_document(code: EmailVerificationCode) -> PasswordResetCodeDocument:
        return PasswordResetCodeDocument(
            user_id=str(code.user_id),
            code=code.code,
            expires_at=code.expires_at,
            attempts=code.attempts,
            resend_available_at=code.resend_available_at,
            created_at=code.created_at,
        )
