from typing import Any
from uuid import UUID

from pydantic import BaseModel

from src.modules.assistant.domain.entities.action_draft import ActionDraft


class ActionRowDTO(BaseModel):
    field: str
    before: str | int | float | bool | None
    after: str | int | float | bool | None
    format: str
    """`text` | `money` | `date` | `percent` | `number` | `bool` | `choice`."""


class ActionDraftDTO(BaseModel):
    """A staged action as the client reads it — status included, because the chat
    history keeps showing it after it was answered. Raw values only: the client
    translates `entity`, `action` and every `field`, and formats money and dates."""

    id: str
    entity: str
    action: str
    target_id: str | None
    title: str
    subtitle: str | None
    rows: list[ActionRowDTO]
    missing: list[str]
    status: str
    result_id: str | None
    currency: str

    @classmethod
    def from_domain(cls, draft: ActionDraft) -> "ActionDraftDTO":
        return cls(
            id=draft.id,
            entity=draft.entity,
            action=draft.action,
            target_id=draft.target_id,
            title=draft.title,
            subtitle=draft.subtitle,
            rows=[
                ActionRowDTO(field=r.field, before=r.before, after=r.after, format=r.format)
                for r in draft.rows
            ],
            missing=list(draft.missing),
            status=draft.status,
            result_id=draft.result_id,
            currency=draft.currency,
        )


class ConfirmActionDraftInputDTO(BaseModel):
    """`overrides` are the card's answers, field → value: what was `missing`, and
    anything the person corrected. An explicit `null` clears a field that may be
    empty (the amount of a recurring payment)."""

    user_id: UUID
    tier: str
    today: str
    draft_id: str
    overrides: dict[str, Any] = {}


class DiscardActionDraftInputDTO(BaseModel):
    user_id: UUID
    draft_id: str


class ActionDraftOutputDTO(BaseModel):
    draft: ActionDraftDTO
