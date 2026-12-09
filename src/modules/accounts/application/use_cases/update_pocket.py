from dataclasses import dataclass

from src.modules.accounts.application.dto.pocket import PocketDTO
from src.modules.accounts.application.dto.pocket_commands import UpdatePocketInputDTO
from src.modules.accounts.application.ports.pocket_repository import PocketRepository
from src.modules.accounts.application.services.account_pockets import AccountPocketsLoader
from src.modules.accounts.domain.errors import (
    PocketExceedsBalanceError,
    PocketExceedsFreeError,
    PocketNotFoundError,
)
from src.modules.accounts.domain.validation import clean_name, ensure_amount


@dataclass
class UpdatePocketUseCase:
    """Renames a pocket and/or moves money between it and the account's free money
    («Pasar plata»).

    The two directions have different ceilings because the money comes from different
    places: **into** the pocket it comes from what is free, **out of** it only what the
    pocket still has left. Neither ever touches the account's balance — the money does not
    leave the account, it only changes which part of it is earmarked.
    """

    books: AccountPocketsLoader
    pocket_repository: PocketRepository

    async def execute(self, input_dto: UpdatePocketInputDTO) -> PocketDTO:
        pocket = await self.pocket_repository.find(input_dto.user_id, input_dto.pocket_id)
        if pocket is None:
            raise PocketNotFoundError()

        name = None if input_dto.name is None else clean_name(input_dto.name)
        move = 0 if input_dto.move is None else ensure_amount(input_dto.move, "Move")

        books = await self.books.for_account(input_dto.user_id, pocket.account_id)
        if move > 0 and move > books.free:
            raise PocketExceedsFreeError(books.free)
        balance = books.balance_of(pocket)
        if move < 0 and -move > max(0, balance):
            raise PocketExceedsBalanceError(max(0, balance))

        updated = pocket.with_updates(name=name, move=move)
        await self.pocket_repository.save(updated)
        return PocketDTO.build(updated, spent=books.spent.get(pocket.id, 0))
