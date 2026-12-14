"""Auth persistence against a real MongoDB: the bits the in-memory fakes cannot prove."""

from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import uuid4

import pytest
from pymongo import AsyncMongoClient

from src.modules.auth.adapters.outbound.persistence.repositories.mongo_password_reset_code_repository import (  # noqa: E501
    MongoPasswordResetCodeRepository,
)
from src.modules.auth.adapters.outbound.persistence.repositories.mongo_refresh_token_repository import (  # noqa: E501
    MongoRefreshTokenRepository,
)
from src.modules.auth.adapters.outbound.persistence.repositories.mongo_verification_code_repository import (  # noqa: E501
    MongoVerificationCodeRepository,
)
from src.modules.auth.domain.entities.email_verification_code import EmailVerificationCode
from src.modules.auth.domain.entities.refresh_token import RefreshToken

NOW = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)


@pytest.mark.asyncio
async def test_revoke_all_for_user_only_touches_that_users_active_tokens(
    mongo_client: AsyncMongoClient[Any],
) -> None:
    repo = MongoRefreshTokenRepository()
    mine, theirs = uuid4(), uuid4()
    expires = NOW + timedelta(days=30)
    own_a = RefreshToken.issue(mine, "a", expires, NOW)
    own_b = RefreshToken.issue(mine, "b", expires, NOW)
    other = RefreshToken.issue(theirs, "c", expires, NOW)
    for token in (own_a, own_b, other):
        await repo.save(token)

    await repo.revoke_all_for_user(mine, NOW + timedelta(hours=1))

    revoked_at = {
        key: (await repo.find_by_hash(key)).revoked_at  # type: ignore[union-attr]
        for key in ("a", "b", "c")
    }
    assert revoked_at == {
        "a": NOW + timedelta(hours=1),
        "b": NOW + timedelta(hours=1),
        "c": None,
    }


@pytest.mark.asyncio
async def test_reset_codes_live_apart_from_verification_codes(
    mongo_client: AsyncMongoClient[Any],
) -> None:
    resets = MongoPasswordResetCodeRepository()
    verifications = MongoVerificationCodeRepository()
    user_id = uuid4()

    def code(value: str) -> EmailVerificationCode:
        return EmailVerificationCode(
            user_id=user_id,
            code=value,
            expires_at=NOW + timedelta(minutes=15),
            attempts=0,
            resend_available_at=NOW,
            created_at=NOW,
        )

    await verifications.save(code("111111"))
    await resets.save(code("222222"))
    await resets.save(code("333333"))

    reset = await resets.find_active_by_user(user_id)
    verification = await verifications.find_active_by_user(user_id)
    assert reset is not None
    assert reset.code == "333333"
    assert verification is not None
    assert verification.code == "111111"

    await resets.delete_by_user(user_id)
    assert await resets.find_active_by_user(user_id) is None
    assert await verifications.find_active_by_user(user_id) is not None
