"""Action drafts against a real MongoDB: what only the store can answer — that of
several confirms arriving together exactly one gets to execute."""

import asyncio
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

from pymongo import AsyncMongoClient

from src.modules.assistant.adapters.outbound.persistence.repositories.mongo_action_drafts import (
    MongoActionDraftRepository,
)
from src.modules.assistant.domain.entities.action_draft import ActionDraft


async def test_only_one_of_many_confirms_takes_the_draft(
    mongo_client: AsyncMongoClient[Any],
) -> None:
    repo = MongoActionDraftRepository()
    owner = uuid4()
    draft = ActionDraft.stage(
        user_id=owner,
        currency="COP",
        entity="goal",
        action="contribute",
        target_id="goal-1",
        title="Viaje",
        subtitle=None,
        rows=(),
        missing=(),
        payload={"amount": 100_000},
        created_at=datetime.now(UTC),
    )
    await repo.save(draft)

    assert not await repo.claim(uuid4(), draft.id)
    taken = await asyncio.gather(*(repo.claim(owner, draft.id) for _ in range(8)))
    assert sum(taken) == 1

    # Refused by its module: given back, and it can be taken again.
    await repo.release(owner, draft.id)
    assert await repo.claim(owner, draft.id)

    # Once confirmed it never comes back.
    await repo.save(draft.confirm("goal-1"))
    await repo.release(owner, draft.id)
    assert not await repo.claim(owner, draft.id)
