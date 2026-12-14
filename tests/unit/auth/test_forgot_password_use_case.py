from datetime import timedelta

import pytest

from src.modules.auth.application.dto.forgot_password import ForgotPasswordInputDTO
from src.modules.auth.application.use_cases.forgot_password import ForgotPasswordUseCase
from src.modules.auth.domain.entities.email_verification_code import EmailVerificationCode
from src.modules.auth.domain.errors import EmailDeliveryError, ResendCooldownError
from tests.unit.auth.fakes import (
    FakeCodeGenerator,
    FakeEmailSender,
    FixedClock,
    InMemoryAuthRepository,
    InMemoryVerificationCodeRepository,
    make_user,
)


def _use_case(
    auth_repo: InMemoryAuthRepository,
    reset_codes: InMemoryVerificationCodeRepository,
    email_sender: FakeEmailSender,
    clock: FixedClock,
) -> ForgotPasswordUseCase:
    return ForgotPasswordUseCase(
        auth_repository=auth_repo,
        password_reset_code_repository=reset_codes,
        code_generator=FakeCodeGenerator("654321"),
        email_sender=email_sender,
        clock=clock,
        code_ttl_minutes=15,
        resend_cooldown_seconds=60,
    )


@pytest.mark.asyncio
@pytest.mark.parametrize("verified", [True, False])
async def test_forgot_password_sends_a_reset_code_to_a_known_user(verified: bool) -> None:
    user = make_user(verified=verified)
    reset_codes = InMemoryVerificationCodeRepository()
    email_sender = FakeEmailSender()

    await _use_case(InMemoryAuthRepository(user), reset_codes, email_sender, FixedClock()).execute(
        ForgotPasswordInputDTO(email="demo@numen.app")
    )

    stored = await reset_codes.find_active_by_user(user.id)
    assert stored is not None
    assert stored.code == "654321"
    assert email_sender.reset_sent == [("demo@numen.app", "654321")]
    assert email_sender.sent == []


@pytest.mark.asyncio
async def test_forgot_password_for_unknown_email_is_silent() -> None:
    email_sender = FakeEmailSender()
    reset_codes = InMemoryVerificationCodeRepository()

    await _use_case(InMemoryAuthRepository(), reset_codes, email_sender, FixedClock()).execute(
        ForgotPasswordInputDTO(email="nobody@numen.app")
    )

    assert email_sender.reset_sent == []
    assert reset_codes.codes == {}


@pytest.mark.asyncio
async def test_forgot_password_within_cooldown_is_rejected() -> None:
    user = make_user(verified=True)
    reset_codes = InMemoryVerificationCodeRepository()
    email_sender = FakeEmailSender()
    clock = FixedClock()
    await reset_codes.save(
        EmailVerificationCode(
            user_id=user.id,
            code="111111",
            expires_at=clock.now() + timedelta(minutes=15),
            attempts=0,
            resend_available_at=clock.now() + timedelta(seconds=60),
            created_at=clock.now(),
        )
    )

    with pytest.raises(ResendCooldownError):
        await _use_case(InMemoryAuthRepository(user), reset_codes, email_sender, clock).execute(
            ForgotPasswordInputDTO(email="demo@numen.app")
        )

    assert email_sender.reset_sent == []


@pytest.mark.asyncio
async def test_forgot_password_frees_the_cooldown_when_delivery_fails() -> None:
    user = make_user(verified=True)
    reset_codes = InMemoryVerificationCodeRepository()
    clock = FixedClock()

    with pytest.raises(EmailDeliveryError):
        await _use_case(
            InMemoryAuthRepository(user),
            reset_codes,
            FakeEmailSender(fail_with=EmailDeliveryError()),
            clock,
        ).execute(ForgotPasswordInputDTO(email="demo@numen.app"))

    stored = await reset_codes.find_active_by_user(user.id)
    assert stored is not None
    assert stored.can_resend(clock.now())
