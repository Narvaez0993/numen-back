from uuid import UUID

from src.modules.accounts.adapters.outbound.persistence.documents.pocket_document import (
    PocketDocument,
)
from src.modules.accounts.adapters.outbound.persistence.mappers.pocket_mapper import (
    PocketMapper,
)
from src.modules.accounts.domain.entities.pocket import Pocket
from src.shared.adapters.outbound.persistence.mongo import current_session


class MongoPocketRepository:
    """Beanie/Mongo implementation of `PocketRepository`.

    Every query is prefixed by `user_id` and served by `ix_user_account_created`.
    """

    async def list_by_user(self, user_id: UUID) -> list[Pocket]:
        docs = (
            await PocketDocument.find(PocketDocument.user_id == str(user_id))
            .sort("+created_at")
            .to_list()
        )
        return [PocketMapper.to_domain(doc) for doc in docs]

    async def list_by_account(self, user_id: UUID, account_id: str) -> list[Pocket]:
        docs = (
            await PocketDocument.find(
                PocketDocument.user_id == str(user_id),
                PocketDocument.account_id == account_id,
            )
            .sort("+created_at")
            .to_list()
        )
        return [PocketMapper.to_domain(doc) for doc in docs]

    async def find(self, user_id: UUID, pocket_id: str) -> Pocket | None:
        doc = await PocketDocument.find_one(
            PocketDocument.id == pocket_id,
            PocketDocument.user_id == str(user_id),
        )
        return PocketMapper.to_domain(doc) if doc else None

    async def save(self, pocket: Pocket) -> None:
        session = current_session()
        existing = await PocketDocument.get(pocket.id, session=session)
        if existing is None:
            await PocketMapper.to_document(pocket).insert(session=session)
            return
        # The account a pocket belongs to never changes: only its name and its money.
        existing.name = pocket.name
        existing.allocated = pocket.allocated
        await existing.save(session=session)

    async def delete(self, user_id: UUID, pocket_id: str) -> None:
        doc = await PocketDocument.find_one(
            PocketDocument.id == pocket_id,
            PocketDocument.user_id == str(user_id),
        )
        if doc is not None:
            await doc.delete(session=current_session())

    async def delete_by_account(self, user_id: UUID, account_id: str) -> None:
        await PocketDocument.find(
            PocketDocument.user_id == str(user_id),
            PocketDocument.account_id == account_id,
        ).delete(session=current_session())
