from collections.abc import Iterable
from typing import Any
from uuid import UUID

from beanie import Document

from src.modules.auth.adapters.outbound.persistence.documents.user_document import UserDocument
from src.shared.adapters.outbound.persistence.mongo import current_session
from src.shared.application.ports.unit_of_work import UnitOfWork


class MongoUserDataEraser:
    """`UserDataEraser` that sweeps every registered collection.

    Each document class is expected to carry a `user_id` (a unit test guards that), so
    a new collection is erased without anyone remembering to list it here. Everything
    runs in one transaction; the user document goes last so that, were the
    transaction ever unavailable, a partial failure would leave an account the user can
    still sign in to and retry on.
    """

    def __init__(self, documents: Iterable[type[Document]], unit_of_work: UnitOfWork) -> None:
        self._owned = [doc for doc in documents if doc is not UserDocument]
        self._unit_of_work = unit_of_work

    async def erase(self, user_id: UUID) -> None:
        await self._unit_of_work.atomic(lambda: self._erase(str(user_id)))

    async def _erase(self, user_id: str) -> None:
        session = current_session()
        for document in self._owned:
            collection: Any = document.get_pymongo_collection()
            await collection.delete_many({"user_id": user_id}, session=session)
        users: Any = UserDocument.get_pymongo_collection()
        await users.delete_many({"_id": user_id}, session=session)
