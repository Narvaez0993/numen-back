from pydantic import BaseModel, Field

# Money fields are integers in the minor unit of the user's currency.


class AccountResponse(BaseModel):
    id: str
    kind: str
    name: str
    sub: str
    icon: str
    color: str
    currency: str
    balance: int


class PocketResponse(BaseModel):
    """A slice of an account, set aside inside the app — nothing moves at the bank."""

    id: str
    account_id: str
    name: str
    allocated: int
    """Total the user put in."""
    spent: int
    """All-time: the sum of the expenses that carry this pocket's id."""
    balance: int
    """`allocated - spent`. Negative once the pocket was overspent."""


class AccountOverviewResponse(AccountResponse):
    pockets: list[PocketResponse]
    free: int
    """`balance` minus what the pockets still hold: the part not set aside."""


class CreditCardResponse(BaseModel):
    id: str
    name: str
    icon: str
    color: str
    currency: str
    debt: int
    limit: int
    cutoff_day: int
    due_day: int | None


class AccountsOverviewResponse(BaseModel):
    currency: str
    accounts: list[AccountOverviewResponse]
    credit_cards: list[CreditCardResponse]
    debit_total: int
    cash_total: int
    tc_debt: int
    net_balance: int
    accounts_count: int
    credit_cards_count: int


class CreateAccountRequest(BaseModel):
    kind: str
    name: str = Field(min_length=1, max_length=40)
    sub: str = Field(default="", max_length=40)
    icon: str = Field(default="", max_length=40)
    color: str = Field(default="", max_length=20)
    balance: int = 0


class UpdateAccountRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=40)
    sub: str | None = Field(default=None, max_length=40)
    icon: str | None = Field(default=None, min_length=1, max_length=40)
    color: str | None = Field(default=None, max_length=20)
    balance: int | None = None


class CreateCreditCardRequest(BaseModel):
    name: str = Field(min_length=1, max_length=40)
    icon: str = Field(default="", max_length=40)
    color: str = Field(default="", max_length=20)
    debt: int = 0
    limit: int
    cutoff_day: int
    due_day: int | None = None


class UpdateCreditCardRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=40)
    icon: str | None = Field(default=None, min_length=1, max_length=40)
    color: str | None = Field(default=None, max_length=20)
    debt: int | None = None
    limit: int | None = None
    cutoff_day: int | None = None
    due_day: int | None = None


class CreatePocketRequest(BaseModel):
    name: str = Field(min_length=1, max_length=40)
    amount: int = Field(default=0, ge=0)
    """Put in from what is free; `0` opens an empty pocket."""


class UpdatePocketRequest(BaseModel):
    """«Pasar plata»: `move > 0` takes from the account's free money into the pocket and
    `move < 0` gives money back to free."""

    name: str | None = Field(default=None, min_length=1, max_length=40)
    move: int | None = None
