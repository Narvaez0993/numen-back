from dataclasses import dataclass, replace
from datetime import timedelta

from src.modules.auth.application.dto.forgot_password import ForgotPasswordInputDTO
from src.modules.auth.application.ports.auth_repository import AuthRepository
from src.modules.auth.application.ports.code_generator import CodeGenerator
from src.modules.auth.application.ports.email_sender import EmailSender
from src.modules.auth.application.ports.verification_code_repository import (
    VerificationCodeRepository,
)
from src.modules.auth.domain.entities.email_verification_code import EmailVerificationCode
from src.modules.auth.domain.errors import EmailDeliveryError, ResendCooldownError
from src.modules.auth.domain.value_objects.email import Email
from src.shared.application.ports.clock import Clock


@dataclass
class ForgotPasswordUseCase:
    """Emails a password-reset code.

    An unknown email returns silently: answering differently would let anyone probe
    which addresses have an account. `password_reset_code_repository` is a separate
    store from the email-verification codes, so the two flows never overwrite each other.
    """

    auth_repository: AuthRepository
    password_reset_code_repository: VerificationCodeRepository
    code_generator: CodeGenerator
    email_sender: EmailSender
    clock: Clock
    code_ttl_minutes: int
    resend_cooldown_seconds: int

    async def execute(self, input_dto: ForgotPasswordInputDTO) -> None:
        user = await self.auth_repository.find_by_email(Email.create(input_dto.email))
        if user is None:
            return

        now = self.clock.now()
        existing = await self.password_reset_code_repository.find_active_by_user(user.id)
        if existing is not None and not existing.can_resend(now):
            raise ResendCooldownError()

        code = EmailVerificationCode(
            user_id=user.id,
            code=self.code_generator.generate(),
            expires_at=now + timedelta(minutes=self.code_ttl_minutes),
            attempts=0,
            resend_available_at=now + timedelta(seconds=self.resend_cooldown_seconds),
            created_at=now,
        )
        await self.password_reset_code_repository.save(code)
        try:
            await self.email_sender.send_password_reset_code(
                user.email.value, code.code, language=user.preferences.language
            )
        except EmailDeliveryError:
            # The code never reached the inbox: do not make the user wait out the cooldown.
            await self.password_reset_code_repository.save(replace(code, resend_available_at=now))
            raise
