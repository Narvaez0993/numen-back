"""Budgets: replace the unique index that had no room for pockets and accounts.

Run it **once per database, before deploying the version that adds pocket and account
caps**:

    uv run python -m migrations.0001_budgets_scope_ref_index

(from the repo root, with `MONGO_URI` / `MONGO_DB_NAME` pointing at the target database)

Why it exists: Beanie only ever *creates* indexes, so the new `ux_user_scope_ref`
(user, scope, category_id, pocket_id, account_id) appears by itself on the next start, but
the old `ux_user_scope_category` (user, scope, category_id) stays behind — and with it in
place a user's second pocket cap collides with their first on `(user, "pocket", null)`.

It is idempotent (dropping an index that is already gone is a no-op, and creating one
that exists with the same definition is too) and touches no document: caps that already
exist read `pocket_id` / `account_id` as `None`, which is exactly what their key says.
"""

import asyncio
from typing import Any

import pymongo
from pymongo import AsyncMongoClient

from src.shared.adapters.outbound.config.settings import get_settings

OLD_INDEX = "ux_user_scope_category"
NEW_INDEX = "ux_user_scope_ref"


async def migrate(collection: Any) -> list[str]:
    """Create the new index, then drop the old one. Returns what it did, for the log."""
    done: list[str] = []
    # New first: at no point is the "one cap per thing" rule unenforced.
    await collection.create_index(
        [
            ("user_id", pymongo.ASCENDING),
            ("scope", pymongo.ASCENDING),
            ("category_id", pymongo.ASCENDING),
            ("pocket_id", pymongo.ASCENDING),
            ("account_id", pymongo.ASCENDING),
        ],
        name=NEW_INDEX,
        unique=True,
    )
    done.append(f"ensured {NEW_INDEX}")
    if OLD_INDEX in await collection.index_information():
        await collection.drop_index(OLD_INDEX)
        done.append(f"dropped {OLD_INDEX}")
    return done


async def main() -> None:
    settings = get_settings()
    client: AsyncMongoClient[Any] = AsyncMongoClient(
        settings.mongo_uri, uuidRepresentation="standard", tz_aware=True
    )
    try:
        for line in await migrate(client[settings.mongo_db_name]["budgets"]):
            print(line)
    finally:
        await client.close()


if __name__ == "__main__":
    asyncio.run(main())
