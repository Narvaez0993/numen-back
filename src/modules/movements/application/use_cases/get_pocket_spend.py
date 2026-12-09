from dataclasses import dataclass

from src.modules.movements.application.dto.spend_breakdown import (
    PocketSpendDTO,
    PocketSpendInputDTO,
    PocketSpendOutputDTO,
)
from src.modules.movements.application.ports.movement_repository import MovementRepository
from src.modules.movements.domain.validation import ensure_occurred_on


@dataclass
class GetPocketSpendUseCase:
    """What each pocket spent, aggregated by the store.

    Building block for `accounts` (a pocket's balance, over all time) and `budgets` (a
    pocket cap, over the month) — the same numbers from one place, so the two screens
    cannot disagree about what a pocket has spent.
    """

    movement_repository: MovementRepository

    async def execute(self, input_dto: PocketSpendInputDTO) -> PocketSpendOutputDTO:
        spends = await self.movement_repository.spend_by_pocket(
            input_dto.user_id,
            None if input_dto.date_from is None else ensure_occurred_on(input_dto.date_from),
            None if input_dto.date_to is None else ensure_occurred_on(input_dto.date_to),
            input_dto.pocket_ids,
        )
        return PocketSpendOutputDTO(pockets=[PocketSpendDTO.from_domain(s) for s in spends])
