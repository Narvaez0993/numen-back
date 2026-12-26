from datetime import UTC, datetime
from typing import Any, ClassVar
from uuid import uuid4

import pymongo
from beanie import Document
from pydantic import Field
from pymongo import IndexModel


class ActionDraftDocument(Document):
    id: str = Field(default_factory=lambda: str(uuid4()))  # type: ignore[assignment]
    user_id: str
    currency: str
    entity: str
    action: str
    target_id: str | None = None
    title: str = ""
    subtitle: str | None = None
    # [{field, before, after, format}] — raw values, shown as they are.
    rows: list[dict[str, Any]] = Field(default_factory=list)
    missing: list[str] = Field(default_factory=list)
    # What confirming executes: field → raw value.
    payload: dict[str, Any] = Field(default_factory=dict)
    status: str
    result_id: str | None = None
    # When a confirm took it. Set once, by whoever gets to execute it.
    claimed_at: datetime | None = None
    captured_via: str = "text"
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))

    class Settings:
        name = "assistant_action_drafts"
        indexes: ClassVar[list[IndexModel]] = [
            IndexModel(
                [("user_id", pymongo.ASCENDING), ("status", pymongo.ASCENDING)],
                name="ix_user_status",
            ),
        ]
