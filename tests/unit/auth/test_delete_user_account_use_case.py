import pytest

from src.modules.auth.application.dto.delete_account import DeleteAccountInputDTO
from src.modules.auth.application.use_cases.delete_user_account import DeleteUserAccountUseCase
from src.modules.auth.domain.errors import InvalidCredentialsError, WrongPasswordError
from tests.unit.auth.fakes import (
    FakePasswordHasher,
    FakeUserDataEraser,
    InMemoryAuthRepository,
    make_user,
)


def _use_case(repo: InMemoryAuthRepository, eraser: FakeUserDataEraser) -> DeleteUserAccountUseCase:
    return DeleteUserAccountUseCase(
        auth_repository=repo,
        password_hasher=FakePasswordHasher(),
        user_data_eraser=eraser,
    )


@pytest.mark.asyncio
async def test_right_password_erases_the_user() -> None:
    user = make_user(verified=True, password="demo1234")
    eraser = FakeUserDataEraser()

    await _use_case(InMemoryAuthRepository(user), eraser).execute(
        DeleteAccountInputDTO(user_id=user.id, password="demo1234")
    )

    assert eraser.erased == [user.id]


@pytest.mark.asyncio
async def test_wrong_password_erases_nothing() -> None:
    user = make_user(verified=True, password="demo1234")
    eraser = FakeUserDataEraser()

    with pytest.raises(WrongPasswordError):
        await _use_case(InMemoryAuthRepository(user), eraser).execute(
            DeleteAccountInputDTO(user_id=user.id, password="nope")
        )

    assert eraser.erased == []


@pytest.mark.asyncio
async def test_missing_user_is_invalid_credentials() -> None:
    eraser = FakeUserDataEraser()

    with pytest.raises(InvalidCredentialsError):
        await _use_case(InMemoryAuthRepository(), eraser).execute(
            DeleteAccountInputDTO(user_id=make_user().id, password="demo1234")
        )

    assert eraser.erased == []
