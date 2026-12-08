from dataclasses import dataclass
from datetime import UTC, datetime
from typing import cast

from src.modules.budgets.application.dto.budget import BudgetDTO
from src.modules.budgets.application.dto.budget_commands import CreateBudgetInputDTO
from src.modules.budgets.application.ports.account_reader import AccountReader
from src.modules.budgets.application.ports.budget_repository import BudgetRepository
from src.modules.budgets.application.ports.category_reader import CategoryReader
from src.modules.budgets.application.ports.pocket_reader import PocketReader
from src.modules.budgets.domain.entities.budget import (
    ALLOWED_SCOPES,
    MAX_TARGET,
    MIN_TARGET,
    Budget,
    Scope,
)
from src.modules.budgets.domain.errors import (
    BudgetAccountNotFoundError,
    BudgetAlreadyExistsError,
    BudgetCategoryNotFoundError,
    BudgetLimitReachedError,
    BudgetPocketNotFoundError,
    InvalidBudgetError,
)


@dataclass
class CreateBudgetUseCase:
    """Sets a cap. The plan gates how many **things** can be watched.

    There is no gate on the global one: a user has a single month ceiling by definition,
    so a second one is a conflict, not an upsell. Every other cap — a category, a pocket
    or an account — is one more thing watched, and Free watches `category_free_limit` of
    them **in total** (Plus as many as it likes): counting per kind would let the same
    user hold three times the limit by spreading it.

    Pockets and accounts the user has since deleted do not count: their caps are no
    longer shown anywhere (see the snapshot), and a slot taken by something the user
    cannot see or remove would be a limit they could never get under.
    """

    budget_repository: BudgetRepository
    category_reader: CategoryReader
    pocket_reader: PocketReader
    account_reader: AccountReader
    category_free_limit: int

    async def execute(self, input_dto: CreateBudgetInputDTO) -> BudgetDTO:
        if input_dto.scope not in ALLOWED_SCOPES:
            raise InvalidBudgetError(f"Invalid scope: {input_dto.scope}")
        if not MIN_TARGET <= input_dto.target <= MAX_TARGET:
            raise InvalidBudgetError("A cap has to be a positive amount")
        scope = cast(Scope, input_dto.scope)

        existing = await self.budget_repository.list_by_user(input_dto.user_id)

        category_id: str | None = None
        pocket_id: str | None = None
        account_id: str | None = None

        if scope == "global":
            if any(budget.scope == "global" for budget in existing):
                raise BudgetAlreadyExistsError()
        else:
            if scope == "category":
                category_id = (input_dto.category_id or "").strip()
                if not category_id:
                    raise InvalidBudgetError("A category cap needs a category")
                if not await self.category_reader.exists(input_dto.user_id, category_id):
                    raise BudgetCategoryNotFoundError()
            elif scope == "pocket":
                pocket_id = (input_dto.pocket_id or "").strip()
                if not pocket_id:
                    raise InvalidBudgetError("A pocket cap needs a pocket")
                found = await self.pocket_reader.accounts_of(input_dto.user_id, [pocket_id])
                if pocket_id not in found:
                    raise BudgetPocketNotFoundError()
            else:
                account_id = (input_dto.account_id or "").strip()
                if not account_id:
                    raise InvalidBudgetError("An account cap needs an account")
                found_accounts = await self.account_reader.existing(input_dto.user_id, [account_id])
                if account_id not in found_accounts:
                    raise BudgetAccountNotFoundError()

            watched = [budget for budget in existing if budget.scope != "global"]
            if any(
                self._same_thing(budget, scope, category_id, pocket_id, account_id)
                for budget in watched
            ):
                raise BudgetAlreadyExistsError()
            if input_dto.tier != "plus" and len(await self._live(input_dto, watched)) >= (
                self.category_free_limit
            ):
                raise BudgetLimitReachedError()

        budget = Budget.create(
            user_id=input_dto.user_id,
            scope=scope,
            category_id=category_id,
            pocket_id=pocket_id,
            account_id=account_id,
            target=input_dto.target,
            since=input_dto.today[:7],
            created_at=datetime.now(UTC),
        )
        await self.budget_repository.save(budget)
        return BudgetDTO.from_domain(budget)

    @staticmethod
    def _same_thing(
        budget: Budget,
        scope: Scope,
        category_id: str | None,
        pocket_id: str | None,
        account_id: str | None,
    ) -> bool:
        return (
            budget.scope == scope
            and budget.category_id == category_id
            and budget.pocket_id == pocket_id
            and budget.account_id == account_id
        )

    async def _live(self, input_dto: CreateBudgetInputDTO, watched: list[Budget]) -> list[Budget]:
        """The watched caps that still point at something: categories as they always
        counted, pockets and accounts only while they exist."""
        pocket_ids = [b.pocket_id for b in watched if b.pocket_id is not None]
        account_ids = [b.account_id for b in watched if b.account_id is not None]
        pockets = await self.pocket_reader.accounts_of(input_dto.user_id, pocket_ids)
        accounts = await self.account_reader.existing(input_dto.user_id, account_ids)
        return [
            b
            for b in watched
            if (b.pocket_id is None or b.pocket_id in pockets)
            and (b.account_id is None or b.account_id in accounts)
        ]
