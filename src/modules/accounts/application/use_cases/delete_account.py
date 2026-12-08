from dataclasses import dataclass

from src.modules.accounts.application.dto.account_commands import DeleteAccountInputDTO
from src.modules.accounts.application.ports.account_repository import AccountRepository
from src.modules.accounts.application.ports.pocket_repository import PocketRepository
from src.modules.accounts.domain.errors import AccountNotFoundError


@dataclass
class DeleteAccountUseCase:
    """Removes the account and the pockets that partitioned it: a pocket is a slice of
    one account, so without it there is nothing left to be a slice of."""

    account_repository: AccountRepository
    pocket_repository: PocketRepository

    async def execute(self, input_dto: DeleteAccountInputDTO) -> None:
        account = await self.account_repository.find(input_dto.user_id, input_dto.account_id)
        if account is None:
            raise AccountNotFoundError()
        await self.account_repository.delete(input_dto.user_id, input_dto.account_id)
        await self.pocket_repository.delete_by_account(input_dto.user_id, input_dto.account_id)
