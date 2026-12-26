from collections.abc import Mapping
from dataclasses import dataclass, replace
from datetime import datetime
from typing import Any
from uuid import UUID, uuid4

from src.modules.assistant.domain.errors import DraftNotPendingError

PENDING = "pending"
CONFIRMED = "confirmed"
DISCARDED = "discarded"

RowValue = str | int | float | bool | None


@dataclass(frozen=True)
class ActionRow:
    """One line of the card: a field, what it was and what it will be.

    Raw values on purpose — the client owns the words and the formatting. `before`
    is `None` when there was nothing (a create); `after` is `None` when there will be
    nothing (a delete); equal values mean "this stays as it is" (the card of a pause
    still says which payment it is about).
    """

    field: str
    before: RowValue
    after: RowValue
    format: str


@dataclass(frozen=True)
class ActionDraft:
    """Something the user asked the agent to DO in the app, not yet confirmed.

    One entity for every manageable thing (a category, an account, a recurring
    payment, a loan…) because they share everything that matters here: the card, the
    lifecycle, the store and the two endpoints. What differs is data — which
    `entity`, which `action`, and the `payload` the confirm step hands to the module
    that owns the rule.

    `missing` is what the agent was not told and must not guess (where a payment is
    taken from, which account a contribution leaves). The card asks; confirming with
    something still missing is refused.
    """

    id: str
    user_id: UUID
    currency: str
    entity: str
    action: str
    target_id: str | None
    """The thing being changed. `None` when the action creates one, or when the
    entity is one-per-person (the reminder settings)."""
    title: str
    """The thing's own name ("Internet"). Empty when it has none of its own."""
    subtitle: str | None
    rows: tuple[ActionRow, ...]
    missing: tuple[str, ...]
    payload: Mapping[str, Any]
    """What the confirm step executes: field → raw value. Opaque to the client."""
    status: str
    result_id: str | None
    """What confirming left behind: the new thing's id, or the one changed. `None`
    while pending and after a delete — there is nothing left to point at."""
    created_at: datetime
    captured_via: str = "text"

    @property
    def pending(self) -> bool:
        return self.status == PENDING

    @classmethod
    def stage(
        cls,
        *,
        user_id: UUID,
        currency: str,
        entity: str,
        action: str,
        target_id: str | None,
        title: str,
        subtitle: str | None,
        rows: tuple[ActionRow, ...],
        missing: tuple[str, ...],
        payload: Mapping[str, Any],
        created_at: datetime,
        captured_via: str = "text",
    ) -> "ActionDraft":
        return cls(
            id=str(uuid4()),
            user_id=user_id,
            currency=currency,
            entity=entity,
            action=action,
            target_id=target_id,
            title=" ".join(title.split()),
            subtitle=subtitle,
            rows=rows,
            missing=missing,
            payload=dict(payload),
            status=PENDING,
            result_id=None,
            created_at=created_at,
            captured_via=captured_via,
        )

    def answered(
        self,
        *,
        payload: Mapping[str, Any],
        rows: tuple[ActionRow, ...],
        missing: tuple[str, ...],
    ) -> "ActionDraft":
        """The card's answers folded in. Only a pending draft takes them."""
        self.ensure_pending()
        return replace(self, payload=dict(payload), rows=rows, missing=missing)

    def confirm(self, result_id: str | None) -> "ActionDraft":
        self.ensure_pending()
        return replace(self, status=CONFIRMED, result_id=result_id)

    def discard(self) -> "ActionDraft":
        self.ensure_pending()
        return replace(self, status=DISCARDED)

    def ensure_pending(self) -> None:
        if not self.pending:
            raise DraftNotPendingError()
