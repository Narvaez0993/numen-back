from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from src.modules.assistant.adapters.outbound.persistence.documents.action_draft_document import (
    ActionDraftDocument,
)
from src.modules.assistant.adapters.outbound.persistence.mappers.action_draft_mapper import (
    ActionDraftMapper,
)
from src.modules.assistant.domain.entities.action_draft import PENDING, ActionDraft
from src.shared.adapters.outbound.persistence.mongo import current_session


class MongoActionDraftRepository:
    """Beanie/Mongo implementation of `ActionDraftRepository`."""

    async def save(self, draft: ActionDraft) -> None:
        session = current_session()
        existing = await ActionDraftDocument.get(draft.id, session=session)
        if existing is None:
            await ActionDraftMapper.to_document(draft).insert(session=session)
            return
        fresh = ActionDraftMapper.to_document(draft)
        existing.rows = fresh.rows
        existing.missing = fresh.missing
        existing.payload = fresh.payload
        existing.status = fresh.status
        existing.result_id = fresh.result_id
        await existing.save(session=session)

    async def save_many(self, drafts: Sequence[ActionDraft]) -> None:
        for draft in drafts:
            await self.save(draft)

    async def find(self, user_id: UUID, draft_id: str) -> ActionDraft | None:
        doc = await ActionDraftDocument.find_one(
            ActionDraftDocument.id == draft_id,
            ActionDraftDocument.user_id == str(user_id),
        )
        return ActionDraftMapper.to_domain(doc) if doc else None

    async def find_many(self, user_id: UUID, draft_ids: Sequence[str]) -> tuple[ActionDraft, ...]:
        docs = await ActionDraftDocument.find(
            {"user_id": str(user_id), "_id": {"$in": list(draft_ids)}}
        ).to_list()
        return tuple(ActionDraftMapper.to_domain(doc) for doc in docs)

    async def claim(self, user_id: UUID, draft_id: str) -> bool:
        # One conditional write, so the database picks the winner. `None` also
        # matches a document stored without the field.
        taken = await self._collection().update_one(
            {
                "_id": draft_id,
                "user_id": str(user_id),
                "status": PENDING,
                "claimed_at": None,
            },
            {"$set": {"claimed_at": datetime.now(UTC)}},
            session=current_session(),
        )
        return bool(taken.modified_count == 1)

    async def release(self, user_id: UUID, draft_id: str) -> None:
        await self._collection().update_one(
            {"_id": draft_id, "user_id": str(user_id), "status": PENDING},
            {"$set": {"claimed_at": None}},
            session=current_session(),
        )

    @staticmethod
    def _collection() -> Any:
        return ActionDraftDocument.get_pymongo_collection()
