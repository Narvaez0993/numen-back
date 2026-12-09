from uuid import UUID

from src.modules.accounts.adapters.outbound.persistence.documents.pocket_document import (
    PocketDocument,
)
from src.modules.accounts.domain.entities.pocket import Pocket


class PocketMapper:
    @staticmethod
    def to_domain(doc: PocketDocument) -> Pocket:
        return Pocket(
            id=doc.id,
            user_id=UUID(doc.user_id),
            account_id=doc.account_id,
            name=doc.name,
            allocated=doc.allocated,
            created_at=doc.created_at,
        )

    @staticmethod
    def to_document(pocket: Pocket) -> PocketDocument:
        return PocketDocument(
            id=pocket.id,
            user_id=str(pocket.user_id),
            account_id=pocket.account_id,
            name=pocket.name,
            allocated=pocket.allocated,
            created_at=pocket.created_at,
        )
