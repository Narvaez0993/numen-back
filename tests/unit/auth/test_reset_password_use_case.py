from datetime import timedelta
from uuid import UUID

import pytest

from src.modules.auth.application.dto.reset_password import ResetPasswordInputDTO
from src.modules.auth.application.use_cases.reset_password import ResetPasswordUseCase
from src.modules.auth.domain.entities.email_verification_code import EmailVerificationCode
from src.modules.auth.domain.entities.refresh_token import RefreshToken
from src.modules.auth.domain.errors import (
    VerificationAttemptsExceededError,
    VerificationCodeExpiredError,
    VerificationCodeInvalidError,
    WeakPasswordError,
)
from tests.unit.auth.fakes import (
    FIXED_NOW,
    FakePasswordHasher,
    FixedClock,
    InMemoryAuthRepository,
    InMemoryRefreshTokenRepository,
    InMemoryVerificationCodeRepository,
    make_session_issuer,
    make_user,
)

MAX_ATTEMPTS = 5


def _seed_code(user_id: UUID, *, attempts: int = 0) -> EmailVerificationCode:
    return EmailVerificationCode(
        user_id=user_id,
        code="123456",
        expires_at=FIXED_NOW + timedelta(minutes=15),
        attempts=attempts,
        resend_available_at=FIXED_NOW + timedelta(seconds=60),
        created_at=FIXED_NOW,
    )


class _Setup:
    def __init__(self, *, clock: FixedClock | None = None, attempts: int = 0) -> None:
        self.user = make_user(verified=False, password="old-password")
        self.auth_repo = InMemoryAuthRepository(self.user)
        self.reset_codes = InMemoryVerificationCodeRepository()
        self.verification_codes = InMemoryVerificationCodeRepository()
        self.refresh_repo = InMemoryRefreshTokenRepository()
        self.clock = clock or FixedClock()
        self.reset_codes.codes[self.user.id] = _seed_code(self.user.id, attempts=attempts)
        self.use_case = ResetPasswordUseCase(
            auth_repository=self.auth_repo,
            password_reset_code_repository=self.reset_codes,
            verification_code_repository=self.verification_codes,
            refresh_token_repository=self.refresh_repo,
            password_hasher=FakePasswordHasher(),
            session_issuer=make_session_issuer(self.clock, self.refresh_repo),
            clock=self.clock,
            max_attempts=MAX_ATTEMPTS,
        )

    async def reset(self, *, code: str = "123456", password: str = "new-password-1"):  # type: ignore[no-untyped-def]
        return await self.use_case.execute(
            ResetPasswordInputDTO(email="demo@numen.app", code=code, new_password=password)
        )


@pytest.mark.asyncio
async def test_reset_changes_password_verifies_user_and_returns_session() -> None:
    setup = _Setup()
    other_token = RefreshToken.issue(
        setup.user.id, "old-hash", FIXED_NOW + timedelta(days=30), FIXED_NOW
    )
    await setup.refresh_repo.save(other_token)
    stranger_token = RefreshToken.issue(
        make_user().id, "stranger-hash", FIXED_NOW + timedelta(days=30), FIXED_NOW
    )
    await setup.refresh_repo.save(stranger_token)
    await setup.verification_codes.save(_seed_code(setup.user.id))
    hasher = FakePasswordHasher()

    result = await setup.reset()

    saved = setup.auth_repo.users[0]
    assert hasher.verify(saved.hashed_password, "new-password-1")
    assert not hasher.verify(saved.hashed_password, "old-password")
    assert saved.email_verified is True
    assert result.access_token.startswith("access-")
    assert result.refresh_token != ""
    by_hash = {t.token_hash: t for t in setup.refresh_repo.tokens}
    assert by_hash["old-hash"].revoked_at == FIXED_NOW
    assert by_hash["stranger-hash"].revoked_at is None
    assert await setup.reset_codes.find_active_by_user(setup.user.id) is None
    assert await setup.verification_codes.find_active_by_user(setup.user.id) is None


@pytest.mark.asyncio
async def test_reset_with_wrong_code_counts_the_attempt() -> None:
    setup = _Setup()

    with pytest.raises(VerificationCodeInvalidError):
        await setup.reset(code="000000")

    stored = await setup.reset_codes.find_active_by_user(setup.user.id)
    assert stored is not None
    assert stored.attempts == 1
    assert setup.auth_repo.users[0].hashed_password.value == "hashed::old-password"


@pytest.mark.asyncio
async def test_reset_rejects_expired_code() -> None:
    clock = FixedClock()
    clock.advance(timedelta(minutes=16))

    with pytest.raises(VerificationCodeExpiredError):
        await _Setup(clock=clock).reset()


@pytest.mark.asyncio
async def test_reset_rejects_when_attempts_exhausted() -> None:
    with pytest.raises(VerificationAttemptsExceededError):
        await _Setup(attempts=MAX_ATTEMPTS).reset()


@pytest.mark.asyncio
async def test_weak_password_does_not_consume_the_code() -> None:
    setup = _Setup()

    with pytest.raises(WeakPasswordError):
        await setup.reset(password="short")

    stored = await setup.reset_codes.find_active_by_user(setup.user.id)
    assert stored is not None
    assert stored.attempts == 0


@pytest.mark.asyncio
async def test_reset_for_unknown_email_is_a_generic_invalid_code() -> None:
    setup = _Setup()

    with pytest.raises(VerificationCodeInvalidError):
        await setup.use_case.execute(
            ResetPasswordInputDTO(
                email="nobody@numen.app", code="123456", new_password="new-password-1"
            )
        )
