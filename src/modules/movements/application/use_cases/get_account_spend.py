from dataclasses import dataclass

from src.modules.movements.application.dto.spend_breakdown import (
    AccountSpendDTO,
    AccountSpendInputDTO,
    AccountSpendOutputDTO,
)
from src.modules.movements.application.ports.movement_repository import MovementRepository
from src.modules.movements.domain.validation import ensure_occurred_on


@dataclass
class GetAccountSpendUseCase:
    """What each account paid out in a range, aggregated by the store — the number an
    account cap is measured against."""

    movement_repository: MovementRepository

    async def execute(self, input_dto: AccountSpendInputDTO) -> AccountSpendOutputDTO:
        spends = await self.movement_repository.spend_by_account(
            input_dto.user_id,
            ensure_occurred_on(input_dto.date_from),
            ensure_occurred_on(input_dto.date_to),
        )
        return AccountSpendOutputDTO(accounts=[AccountSpendDTO.from_domain(s) for s in spends])
