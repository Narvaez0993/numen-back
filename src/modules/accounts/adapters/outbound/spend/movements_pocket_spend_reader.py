from dataclasses import dataclass
from uuid import UUID

from src.modules.movements.application.dto.spend_breakdown import PocketSpendInputDTO
from src.modules.movements.application.use_cases.get_pocket_spend import GetPocketSpendUseCase


@dataclass
class MovementsPocketSpendReader:
    """`PocketSpendReader` backed by the movements module.

    Talks to its use case, never to its documents: the aggregation lives with the
    collection that owns it and this is only the translation into what a pocket needs.
    """

    get_pocket_spend: GetPocketSpendUseCase

    async def spent_by_pocket(self, user_id: UUID, pocket_ids: list[str]) -> dict[str, int]:
        if not pocket_ids:
            return {}
        output = await self.get_pocket_spend.execute(
            PocketSpendInputDTO(user_id=user_id, pocket_ids=pocket_ids)
        )
        return {row.pocket_id: row.spent for row in output.pockets}
