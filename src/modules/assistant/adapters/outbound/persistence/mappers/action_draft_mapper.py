from uuid import UUID

from src.modules.assistant.adapters.outbound.persistence.documents.action_draft_document import (
    ActionDraftDocument,
)
from src.modules.assistant.domain.entities.action_draft import ActionDraft, ActionRow


class ActionDraftMapper:
    @staticmethod
    def to_domain(doc: ActionDraftDocument) -> ActionDraft:
        return ActionDraft(
            id=doc.id,
            user_id=UUID(doc.user_id),
            currency=doc.currency,
            entity=doc.entity,
            action=doc.action,
            target_id=doc.target_id,
            title=doc.title,
            subtitle=doc.subtitle,
            rows=tuple(
                ActionRow(
                    field=str(row["field"]),
                    before=row.get("before"),
                    after=row.get("after"),
                    format=str(row.get("format", "text")),
                )
                for row in doc.rows
            ),
            missing=tuple(doc.missing),
            payload=dict(doc.payload),
            status=doc.status,
            result_id=doc.result_id,
            created_at=doc.created_at,
            captured_via=doc.captured_via,
        )

    @staticmethod
    def to_document(draft: ActionDraft) -> ActionDraftDocument:
        return ActionDraftDocument(
            id=draft.id,
            user_id=str(draft.user_id),
            currency=draft.currency,
            entity=draft.entity,
            action=draft.action,
            target_id=draft.target_id,
            title=draft.title,
            subtitle=draft.subtitle,
            rows=[
                {"field": r.field, "before": r.before, "after": r.after, "format": r.format}
                for r in draft.rows
            ],
            missing=list(draft.missing),
            payload=dict(draft.payload),
            status=draft.status,
            result_id=draft.result_id,
            created_at=draft.created_at,
            captured_via=draft.captured_via,
        )
