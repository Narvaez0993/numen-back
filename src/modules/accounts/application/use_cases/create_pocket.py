from dataclasses import dataclass

from src.modules.accounts.application.dto.pocket import PocketDTO
from src.modules.accounts.application.dto.pocket_commands import CreatePocketInputDTO
from src.modules.accounts.application.ports.pocket_repository import PocketRepository
from src.modules.accounts.application.services.account_pockets import AccountPocketsLoader
from src.modules.accounts.domain.entities.pocket import Pocket
from src.modules.accounts.domain.errors import PocketExceedsFreeError
from src.modules.accounts.domain.validation import clean_name, ensure_positive_amount
from src.shared.application.ports.clock import Clock


@dataclass
class CreatePocketUseCase:
    """Opens a pocket inside an account and puts `amount` into it from what is free.

    Nothing happens at the bank, and the account's balance does not move: the amount only
    stops being *free*. That is also why `amount <= free` is the one rule — a pocket
    cannot be funded with money the account does not have unassigned, or the account's
    balance would no longer cover its pockets.

    Zero is always allowed: an empty pocket takes nothing from anyone, and an overdrawn
    account (negative free) must still be able to name a pocket it will fill later.
    """

    books: AccountPocketsLoader
    pocket_repository: PocketRepository
    clock: Clock

    async def execute(self, input_dto: CreatePocketInputDTO) -> PocketDTO:
        name = clean_name(input_dto.name)
        amount = ensure_positive_amount(input_dto.amount, "Amount")

        books = await self.books.for_account(input_dto.user_id, input_dto.account_id)
        if amount > 0 and amount > books.free:
            raise PocketExceedsFreeError(books.free)

        pocket = Pocket.create(
            user_id=input_dto.user_id,
            account_id=input_dto.account_id,
            name=name,
            allocated=amount,
            created_at=self.clock.now(),
        )
        await self.pocket_repository.save(pocket)
        return PocketDTO.build(pocket, spent=0)
