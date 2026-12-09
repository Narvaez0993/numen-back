from dataclasses import dataclass

from src.modules.accounts.application.dto.pocket_commands import DeletePocketInputDTO
from src.modules.accounts.application.ports.pocket_repository import PocketRepository
from src.modules.accounts.domain.errors import PocketNotFoundError


@dataclass
class DeletePocketUseCase:
    """Removes the pocket; whatever it still held simply becomes free again.

    No money moves and no movement is touched: the expenses that were counted in it keep
    their `pocket_id` as history (they still happened), they just have no pocket left to
    be counted in.
    """

    pocket_repository: PocketRepository

    async def execute(self, input_dto: DeletePocketInputDTO) -> None:
        pocket = await self.pocket_repository.find(input_dto.user_id, input_dto.pocket_id)
        if pocket is None:
            raise PocketNotFoundError()
        await self.pocket_repository.delete(input_dto.user_id, input_dto.pocket_id)
