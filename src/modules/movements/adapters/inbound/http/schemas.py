from typing import Literal

from pydantic import BaseModel, Field

# `amount` is a positive integer in the minor unit of the user's currency; the sign
# is a consequence of `type`. `occurred_on` is a date (`YYYY-MM-DD`), not a instant.

# What a request may point at. The domain also knows `goal`, but pocket transfers are
# minted only by the goals module through its port — never from this form.
RequestSourceType = Literal["account", "credit_card"]


class MovementResponse(BaseModel):
    id: str
    type: str
    description: str
    amount: int
    currency: str
    source_type: str
    source_id: str
    destination_type: str | None
    destination_id: str | None
    category_id: str | None
    occurred_on: str
    captured_via: str
    pocket_id: str | None = None
    """The pocket of the source account the expense came out of; `null` when it came out
    of the account's free money."""
    counts_in: str | None = None
    """`YYYY-MM` of the month an income counts in when it is the one after `occurred_on`;
    `null` when it counts in the month of its date."""
    subscription_id: str | None = None
    """Present when a subscription's charge produced it — that is what makes the
    client show the "recurring" badge. Read-only: it is not part of any request."""


class MovementsListResponse(BaseModel):
    movements: list[MovementResponse]


class CreateMovementRequest(BaseModel):
    type: str
    description: str = Field(min_length=1, max_length=80)
    amount: int
    source_type: RequestSourceType
    source_id: str = Field(min_length=1, max_length=64)
    destination_type: str | None = None
    destination_id: str | None = Field(default=None, max_length=64)
    category_id: str | None = Field(default=None, max_length=64)
    pocket_id: str | None = Field(default=None, max_length=64)
    """Optional, and only for an expense from an account: the pocket the money comes out
    of. It must be a pocket of `source_id`."""
    counts_in: str | None = Field(default=None, min_length=7, max_length=7)
    """Optional, and only for an income: `YYYY-MM` of the month **after** `occurred_on`,
    when the money is really for that month. The same month as `occurred_on` is no mark."""
    # Only a length guard here: the domain owns the "is this a real day" rule and
    # answers with a message that says what it expected.
    occurred_on: str = Field(min_length=1, max_length=10)
    captured_via: str = "manual"


class UpdateMovementRequest(BaseModel):
    """Everything optional: absent fields keep their stored value. `type` cannot
    change (see `UpdateMovementInputDTO`)."""

    description: str | None = Field(default=None, min_length=1, max_length=80)
    amount: int | None = None
    source_type: RequestSourceType | None = None
    source_id: str | None = Field(default=None, min_length=1, max_length=64)
    destination_type: str | None = None
    destination_id: str | None = Field(default=None, min_length=1, max_length=64)
    category_id: str | None = Field(default=None, max_length=64)
    pocket_id: str | None = Field(default=None, max_length=64)
    """Set it to move the expense into a pocket of its source account, or send an explicit
    `null` to take it out of its pocket. Absent keeps the stored value."""
    counts_in: str | None = Field(default=None, min_length=7, max_length=7)
    """For an income: the month after its date it counts in, or an explicit `null` to count
    it in its own month. Absent keeps the mark while it is still the month after the date
    (editing the date to another month drops it)."""
    occurred_on: str | None = Field(default=None, min_length=1, max_length=10)


class CategorySpendResponse(BaseModel):
    """`category_id: null` is the unclassified bucket."""

    category_id: str | None
    spent: int
    count: int


class MovementSummaryResponse(BaseModel):
    date_from: str
    date_to: str
    expense_total: int
    income_total: int
    count: int
    by_category: list[CategorySpendResponse]
