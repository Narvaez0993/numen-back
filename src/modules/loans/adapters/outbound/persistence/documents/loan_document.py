from datetime import UTC, datetime
from typing import ClassVar
from uuid import uuid4

import pymongo
from beanie import Document
from pydantic import BaseModel, Field
from pymongo import IndexModel


class PrepaymentEmbedded(BaseModel):
    id: str
    on: str
    amount: float
    mode: str


class LoanDocument(Document):
    id: str = Field(default_factory=lambda: str(uuid4()))  # type: ignore[assignment]
    user_id: str
    name: str
    bank: str
    kind: str
    rate_ea: float
    inflation_ea: float = 0
    # The last figure known to be true. What is owed today is derived on read from
    # this, `as_of` and the terms — never stored.
    balance: float
    as_of: str
    payment: float
    insurance: float = 0
    pay_day: int
    extra_monthly: float = 0
    adjusted_on: str | None = None
    prepayments: list[PrepaymentEmbedded] = Field(default_factory=list)
    # Absent on documents written before reminders existed: they read as the default.
    remind: str = "day_before"
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))

    class Settings:
        name = "loans"
        indexes: ClassVar[list[IndexModel]] = [
            IndexModel([("user_id", pymongo.ASCENDING)], name="ix_user"),
        ]
