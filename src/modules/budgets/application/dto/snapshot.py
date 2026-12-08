from pydantic import BaseModel

from src.modules.budgets.application.dto.budget import CapDTO
from src.modules.budgets.application.ports.spend_reader import MerchantSpendView
from src.modules.budgets.domain.entities.budget import Budget
from src.modules.budgets.domain.spending_cap import CapProgress


class MerchantDTO(BaseModel):
    """A merchant as the user wrote it — there is no catalog behind this."""

    label: str
    spent: int
    count: int

    @classmethod
    def from_view(cls, view: MerchantSpendView) -> "MerchantDTO":
        return cls(label=view.label, spent=view.spent, count=view.count)


class CategoryCapProgressDTO(CapDTO):
    """A category cap measured, without the merchants behind it — what Home needs to put
    a category's spending against the limit its owner set."""

    category_id: str

    @classmethod
    def for_category(cls, budget: Budget, cap: CapProgress) -> "CategoryCapProgressDTO":
        return cls(**CapDTO.build(budget, cap).model_dump(), category_id=str(budget.category_id))


class CategoryCapDTO(CapDTO):
    """A category cap. Travels with the **id**, never the name: the client resolves the
    label from the catalog it already caches, so renaming a category updates this screen
    for free."""

    category_id: str
    count: int
    top_merchants: list[MerchantDTO]

    @classmethod
    def for_category(
        cls,
        budget: Budget,
        cap: CapProgress,
        *,
        count: int,
        merchants: list[MerchantSpendView],
    ) -> "CategoryCapDTO":
        return cls(
            **CapDTO.build(budget, cap).model_dump(),
            category_id=str(budget.category_id),
            count=count,
            top_merchants=[MerchantDTO.from_view(view) for view in merchants],
        )


class PocketCapDTO(CapDTO):
    """A pocket cap. Travels with the ids, never the names: the client resolves both from
    the accounts overview it already has (and groups pockets by `account_id`)."""

    pocket_id: str
    account_id: str
    count: int

    @classmethod
    def for_pocket(
        cls, budget: Budget, cap: CapProgress, *, account_id: str, count: int
    ) -> "PocketCapDTO":
        return cls(
            **CapDTO.build(budget, cap).model_dump(),
            pocket_id=str(budget.pocket_id),
            account_id=account_id,
            count=count,
        )


class AccountCapDTO(CapDTO):
    """An account cap: what leaves the account in the month, pockets included."""

    account_id: str
    count: int

    @classmethod
    def for_account(cls, budget: Budget, cap: CapProgress, *, count: int) -> "AccountCapDTO":
        return cls(
            **CapDTO.build(budget, cap).model_dump(),
            account_id=str(budget.account_id),
            count=count,
        )


class BudgetsSnapshotDTO(BaseModel):
    """The Topes screen in one read.

    `month` is the global ceiling — `null` for someone who has not set one (the product
    no longer offers it, so that is now the usual case), and the screen never shows a $0
    cap they would appear to have blown on day one.

    The caps are **not additive**: each one warns about its own spending, and an expense
    that fits a category, a pocket and an account counts in all three. Summing them would
    invent a budget the user never set. `pockets` and `accounts` leave out the caps whose
    pocket or account no longer exists.

    `total_days` is the month's length: with `days_elapsed` it places today's pace on the
    bar without the client doing calendar arithmetic.
    """

    currency: str
    period: str
    days_left: int
    days_elapsed: int
    total_days: int
    month: CapDTO | None
    categories: list[CategoryCapDTO]
    pockets: list[PocketCapDTO]
    accounts: list[AccountCapDTO]
