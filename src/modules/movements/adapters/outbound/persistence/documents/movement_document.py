from datetime import UTC, datetime
from typing import ClassVar
from uuid import uuid4

import pymongo
from beanie import Document
from pydantic import Field
from pymongo import IndexModel


class MovementDocument(Document):
    id: str = Field(default_factory=lambda: str(uuid4()))  # type: ignore[assignment]
    user_id: str
    type: str
    description: str
    amount: int
    currency: str
    source_type: str
    source_id: str
    destination_type: str | None = None
    destination_id: str | None = None
    category_id: str | None = None
    # Date without time: the day the user says it happened (timezone-proof, and
    # ISO strings compare correctly for range queries).
    occurred_on: str
    captured_via: str
    # Set only for a movement produced by a subscription charge (see subscriptions).
    subscription_id: str | None = None
    # The pocket of the source account an expense came out of (see accounts). Absent on
    # every movement that predates pockets, which reads as `None`.
    pocket_id: str | None = None
    # `YYYY-MM`: the month an income counts in when it is the one after `occurred_on`.
    # Absent on every older movement (= counts in its own month), so no migration.
    counts_in: str | None = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))

    class Settings:
        name = "movements"
        # Serves the month listing and gives it a stable order in one index:
        # every query is tenant-scoped and sorted newest first.
        indexes: ClassVar[list[IndexModel]] = [
            IndexModel(
                [
                    ("user_id", pymongo.ASCENDING),
                    ("occurred_on", pymongo.DESCENDING),
                    ("created_at", pymongo.DESCENDING),
                ],
                name="ix_user_date",
            ),
            # A pocket's balance sums its expenses over ALL time, and the listing filters
            # by it: both start at `(user, pocket)`. Partial, because most movements have
            # no pocket and an index entry per one of them would be pure weight.
            IndexModel(
                [
                    ("user_id", pymongo.ASCENDING),
                    ("pocket_id", pymongo.ASCENDING),
                    ("occurred_on", pymongo.DESCENDING),
                ],
                name="ix_user_pocket",
                partialFilterExpression={"pocket_id": {"$type": "string"}},
            ),
        ]
