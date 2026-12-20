"""The user's time zone against a real MongoDB: it survives a save, an account
written before the field existed reads as "never reported", and the readers the
jobs use hand every sweep a zone."""

from typing import Any

import pytest
from pymongo import AsyncMongoClient

from src.modules.assistant.adapters.outbound.auth.auth_users_reader import AuthUsersReader
from src.modules.auth.adapters.outbound.persistence.documents.user_document import UserDocument
from src.modules.auth.adapters.outbound.persistence.repositories.mongo_auth_repository import (
    MongoAuthRepository,
)
from src.modules.notifications.adapters.outbound.auth.auth_recipient_reader import (
    AuthRecipientReader,
)
from src.modules.subscriptions.adapters.outbound.auth.auth_timezone_reader import (
    AuthTimezoneReader,
)
from tests.unit.auth.fakes import make_user


@pytest.mark.asyncio
async def test_the_time_zone_survives_a_save_and_reaches_every_reader(
    mongo_client: AsyncMongoClient[Any],
) -> None:
    repository = MongoAuthRepository()
    user = make_user(verified=True)
    await repository.save(user)

    moved = user.with_preferences(user.preferences.patched(timezone="Europe/Madrid"))
    await repository.save(moved)

    stored = await repository.find_by_id(user.id)
    assert stored is not None
    assert stored.preferences.timezone == "Europe/Madrid"
    assert await AuthTimezoneReader(repository).timezone_of(user.id) == "Europe/Madrid"
    recipient = await AuthRecipientReader(repository).find(user.id)
    assert recipient is not None
    assert recipient.timezone == "Europe/Madrid"
    (swept,) = await AuthUsersReader().list_users()
    assert swept.timezone == "Europe/Madrid"


@pytest.mark.asyncio
async def test_an_account_older_than_the_field_reads_as_bogota_with_no_zone_of_its_own(
    mongo_client: AsyncMongoClient[Any],
) -> None:
    repository = MongoAuthRepository()
    user = make_user(verified=True)
    await repository.save(user)
    await UserDocument.get_pymongo_collection().update_one(
        {"_id": str(user.id)}, {"$unset": {"preferences.timezone": ""}}
    )

    stored = await repository.find_by_id(user.id)
    assert stored is not None
    assert stored.preferences.timezone is None
    assert stored.preferences.effective_timezone == "America/Bogota"
    assert await AuthTimezoneReader(repository).timezone_of(user.id) == "America/Bogota"
    # The reminder keeps trusting the phone's offset: the reader says "no zone".
    recipient = await AuthRecipientReader(repository).find(user.id)
    assert recipient is not None
    assert recipient.timezone is None
    (swept,) = await AuthUsersReader().list_users()
    assert swept.timezone == "America/Bogota"
