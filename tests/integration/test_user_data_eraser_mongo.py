"""Deleting an account against a real MongoDB: nothing of theirs survives, nobody else's moves."""

from typing import Any
from uuid import UUID, uuid4

import pytest
from pymongo import AsyncMongoClient

from src.core.documents import ALL_DOCUMENTS
from src.core.persistence.mongo_user_data_eraser import MongoUserDataEraser
from src.modules.auth.adapters.outbound.persistence.documents.user_document import UserDocument
from src.shared.adapters.outbound.persistence.mongo_unit_of_work import MongoUnitOfWork

_OWNED = [doc for doc in ALL_DOCUMENTS if doc is not UserDocument]


async def _seed(user_id: UUID) -> None:
    """One bare document per collection: enough to prove the sweep reaches it."""
    await UserDocument.get_pymongo_collection().insert_one(
        {"_id": str(user_id), "email": f"{user_id}@numen.app"}
    )
    for document in _OWNED:
        collection = document.get_pymongo_collection()
        row: dict[str, Any] = {"_id": str(uuid4()), "user_id": str(user_id)}
        # Unique indexes reject two bare documents that both lack the indexed field.
        for index in (await collection.index_information()).values():
            if index.get("unique"):
                for field, _direction in index["key"]:
                    row.setdefault(field, str(uuid4()))
        await collection.insert_one(row)


async def _count_for(user_id: UUID) -> int:
    total = await UserDocument.get_pymongo_collection().count_documents({"_id": str(user_id)})
    for document in _OWNED:
        total += await document.get_pymongo_collection().count_documents({"user_id": str(user_id)})
    return total


@pytest.mark.asyncio
async def test_erase_removes_every_trace_of_the_user_and_nothing_else(
    mongo_client: AsyncMongoClient[Any],
) -> None:
    gone, kept = uuid4(), uuid4()
    await _seed(gone)
    await _seed(kept)
    assert len(_OWNED) >= 5
    eraser = MongoUserDataEraser(ALL_DOCUMENTS, MongoUnitOfWork(mongo_client))

    await eraser.erase(gone)

    assert await _count_for(gone) == 0
    assert await _count_for(kept) == len(_OWNED) + 1
