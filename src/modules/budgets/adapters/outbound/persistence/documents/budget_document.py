from datetime import UTC, datetime
from typing import ClassVar
from uuid import uuid4

import pymongo
from beanie import Document
from pydantic import Field
from pymongo import IndexModel


class BudgetDocument(Document):
    id: str = Field(default_factory=lambda: str(uuid4()))  # type: ignore[assignment]
    user_id: str
    scope: str
    category_id: str | None = None
    # What a `pocket` / `account` cap watches. Absent on every cap that predates them,
    # which reads as `None`.
    pocket_id: str | None = None
    account_id: str | None = None
    target: int
    # `YYYY-MM`: the month the current target was set in. A cap is standing, not
    # monthly, so this is a stamp for later features and never a filter for reads.
    since: str
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))

    class Settings:
        name = "budgets"
        indexes: ClassVar[list[IndexModel]] = [
            # One global cap per user and one cap per category, pocket or account — the
            # rule lives here and not only in the use case, so two concurrent requests
            # cannot both pass the check and write a second cap on the same thing. Mongo
            # indexes nulls, so the references a scope does not use are null and collide
            # exactly as intended (two `global` rows share all three).
            #
            # It replaced `ux_user_scope_category`, whose key had no room for a pocket or
            # an account: with it still in place a user's second pocket cap would collide
            # with the first on `(user, "pocket", null)`. See `migrations/` — the old
            # index has to be dropped by hand, Beanie never removes one.
            IndexModel(
                [
                    ("user_id", pymongo.ASCENDING),
                    ("scope", pymongo.ASCENDING),
                    ("category_id", pymongo.ASCENDING),
                    ("pocket_id", pymongo.ASCENDING),
                    ("account_id", pymongo.ASCENDING),
                ],
                name="ux_user_scope_ref",
                unique=True,
            ),
        ]
