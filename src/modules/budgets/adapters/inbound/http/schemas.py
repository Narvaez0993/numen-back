from pydantic import BaseModel, Field

# Targets are integers in the minor unit of the user's currency, which the server owns:
# no request body carries a currency.


class CreateBudgetRequest(BaseModel):
    scope: str
    """`category`, `pocket` or `account`: what the cap watches (`global` still exists for
    the caps already set, but the product no longer offers it). Send the matching id."""
    category_id: str | None = None
    pocket_id: str | None = None
    account_id: str | None = None
    target: int = Field(gt=0)


class UpdateBudgetRequest(BaseModel):
    """Only the number. Moving a cap to another category is a delete plus a create."""

    target: int = Field(gt=0)


class BudgetResponse(BaseModel):
    id: str
    scope: str
    category_id: str | None
    pocket_id: str | None = None
    account_id: str | None = None
    target: int
    since: str
    """`YYYY-MM` — the month this value was set in. The cap itself is standing: it
    applies to every month from then on until the user changes it."""


class CapResponse(BaseModel):
    """A cap and the month measured against it. Every field is derived."""

    id: str
    target: int
    spent: int
    remaining: int
    """Negative once the user is over the cap — reported, not clamped to zero."""
    used: float
    """`spent / target`, uncapped: `1.4` is 140%."""
    per_day: int | None
    """What is left divided by the days that are left, **today included**: the answer
    to "how much for today and the rest". `null` once the cap is spent."""
    projected: int | None
    """Where the month closes at the current rate; `null` in its first days."""
    over: int | None
    """How much past the cap it would close; `null` when it closes inside."""
    runs_out_on: str | None = None
    """`YYYY-MM-DD`: the day the cap is spent if the month keeps its pace. `null` when it
    lasts the month, in the first days, or once it is already spent."""


class MerchantResponse(BaseModel):
    label: str
    spent: int
    count: int


class CategoryCapResponse(CapResponse):
    category_id: str
    count: int
    top_merchants: list[MerchantResponse]


class PocketCapResponse(CapResponse):
    pocket_id: str
    account_id: str
    """The account the pocket belongs to — the client groups pocket caps by it."""
    count: int
    """Expenses counted against the cap this month."""


class AccountCapResponse(CapResponse):
    account_id: str
    count: int
    """Expenses paid from the account this month, pockets included."""


class BudgetsSnapshotResponse(BaseModel):
    currency: str
    period: str
    days_left: int
    days_elapsed: int
    total_days: int
    """The month's length. Today's pace on a bar is `days_elapsed / total_days`."""
    month: CapResponse | None
    """The global ceiling; `null` when the user has not set one."""
    categories: list[CategoryCapResponse]
    """Only the categories the user chose to watch, most urgent first. **Not additive
    with `month`**: every expense counts against the ceiling regardless."""
    pockets: list[PocketCapResponse]
    """Caps on a pocket, most used first. A cap whose pocket was deleted is left out."""
    accounts: list[AccountCapResponse]
    """Caps on an account, most used first. A cap whose account was deleted is left out."""
