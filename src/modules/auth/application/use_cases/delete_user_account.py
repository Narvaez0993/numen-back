from dataclasses import dataclass

from src.modules.auth.application.dto.delete_account import DeleteAccountInputDTO
from src.modules.auth.application.ports.auth_repository import AuthRepository
from src.modules.auth.application.ports.password_hasher import PasswordHasher
from src.modules.auth.application.ports.user_data_eraser import UserDataEraser
from src.modules.auth.domain.errors import InvalidCredentialsError, WrongPasswordError


@dataclass
class DeleteUserAccountUseCase:
    """Erases the signed-in user and all their data after they re-type their password.

    Named apart from the bank-account use case in `accounts`: this one is the login.
    """

    auth_repository: AuthRepository
    password_hasher: PasswordHasher
    user_data_eraser: UserDataEraser

    async def execute(self, input_dto: DeleteAccountInputDTO) -> None:
        user = await self.auth_repository.find_by_id(input_dto.user_id)
        if user is None:
            raise InvalidCredentialsError()

        if not self.password_hasher.verify(user.hashed_password, input_dto.password):
            raise WrongPasswordError()

        await self.user_data_eraser.erase(user.id)
