from dataclasses import dataclass

from src.modules.auth.application.dto.reset_password import ResetPasswordInputDTO
from src.modules.auth.application.dto.session import AuthSessionDTO
from src.modules.auth.application.ports.auth_repository import AuthRepository
from src.modules.auth.application.ports.password_hasher import PasswordHasher
from src.modules.auth.application.ports.refresh_token_repository import RefreshTokenRepository
from src.modules.auth.application.ports.verification_code_repository import (
    VerificationCodeRepository,
)
from src.modules.auth.application.services.session_issuer import SessionIssuer
from src.modules.auth.domain.errors import (
    VerificationAttemptsExceededError,
    VerificationCodeExpiredError,
    VerificationCodeInvalidError,
)
from src.modules.auth.domain.value_objects.email import Email
from src.modules.auth.domain.value_objects.password_rules import ensure_strong_password
from src.shared.application.ports.clock import Clock


@dataclass
class ResetPasswordUseCase:
    """Swaps the password for one emailed code and signs the user in.

    Owning the inbox proves the email, so the account also becomes verified. Every
    refresh token is revoked: whoever held the old password must not stay signed in.
    The new password is checked first so a typo does not burn the one-time code.
    """

    auth_repository: AuthRepository
    password_reset_code_repository: VerificationCodeRepository
    verification_code_repository: VerificationCodeRepository
    refresh_token_repository: RefreshTokenRepository
    password_hasher: PasswordHasher
    session_issuer: SessionIssuer
    clock: Clock
    max_attempts: int

    async def execute(self, input_dto: ResetPasswordInputDTO) -> AuthSessionDTO:
        ensure_strong_password(input_dto.new_password)

        user = await self.auth_repository.find_by_email(Email.create(input_dto.email))
        if user is None:
            raise VerificationCodeInvalidError()

        code = await self.password_reset_code_repository.find_active_by_user(user.id)
        if code is None:
            raise VerificationCodeInvalidError()

        now = self.clock.now()
        if code.is_expired(now):
            raise VerificationCodeExpiredError()

        if code.attempts_exhausted(self.max_attempts):
            raise VerificationAttemptsExceededError()

        if code.code != input_dto.code:
            await self.password_reset_code_repository.save(code.with_failed_attempt())
            raise VerificationCodeInvalidError()

        updated = user.with_password(self.password_hasher.hash(input_dto.new_password)).verified()
        await self.auth_repository.save(updated)
        await self.refresh_token_repository.revoke_all_for_user(user.id, now)
        await self.password_reset_code_repository.delete_by_user(user.id)
        await self.verification_code_repository.delete_by_user(user.id)
        return await self.session_issuer.issue(updated)
