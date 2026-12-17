"""Notifications against a real MongoDB: what only the store can answer — that a
token is one document however often it registers, that saving settings and marking a
reminder as sent never undo each other, and that documents written before `remind`
existed read as the day before."""

from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import uuid4

from pymongo import AsyncMongoClient

from src.modules.loans.adapters.outbound.persistence.documents.loan_document import (
    LoanDocument,
)
from src.modules.loans.adapters.outbound.persistence.repositories.mongo_loan_repository import (
    MongoLoanRepository,
)
from src.modules.notifications.adapters.outbound.persistence.documents.device_document import (
    DeviceDocument,
)
from src.modules.notifications.adapters.outbound.persistence.repositories.mongo_device_repository import (  # noqa: E501
    MongoDeviceRepository,
)
from src.modules.notifications.adapters.outbound.persistence.repositories.mongo_settings_repository import (  # noqa: E501
    MongoSettingsRepository,
)
from src.modules.notifications.adapters.outbound.subscriptions.subscriptions_schedule_reader import (  # noqa: E501
    SubscriptionsScheduleReader,
)
from src.modules.notifications.domain.entities.device import Device
from src.modules.notifications.domain.entities.notification_settings import (
    NotificationSettings,
)
from src.modules.subscriptions.adapters.outbound.persistence.documents.subscription_document import (  # noqa: E501
    SubscriptionDocument,
)
from src.modules.subscriptions.adapters.outbound.persistence.repositories.mongo_subscription_repository import (  # noqa: E501
    MongoSubscriptionRepository,
)

NOW = datetime(2026, 12, 16, 13, 0, tzinfo=UTC)


def _device(user_id: Any, token: str = "token-1", **over: Any) -> Device:
    fields: dict[str, Any] = {
        "token": token,
        "user_id": user_id,
        "platform": "android",
        "utc_offset_minutes": -300,
        "registered_at": NOW,
        **over,
    }
    return Device(**fields)


async def test_a_token_is_one_device_that_moves_to_whoever_registered_it_last(
    mongo_client: AsyncMongoClient[Any],
) -> None:
    repo = MongoDeviceRepository()
    first, second = uuid4(), uuid4()

    await repo.upsert(_device(first))
    await repo.upsert(_device(first, utc_offset_minutes=60, registered_at=NOW + timedelta(hours=1)))
    await repo.upsert(_device(first, "token-2", platform="ios"))

    mine = sorted(await repo.list_by_user(first), key=lambda d: d.token)
    assert [(d.token, d.platform, d.utc_offset_minutes) for d in mine] == [
        ("token-1", "android", 60),
        ("token-2", "ios", -300),
    ]
    assert mine[0].registered_at == NOW + timedelta(hours=1)

    await repo.upsert(_device(second))
    assert [d.token for d in await repo.list_by_user(first)] == ["token-2"]
    assert [d.token for d in await repo.list_by_user(second)] == ["token-1"]
    assert await DeviceDocument.get_pymongo_collection().count_documents({}) == 2


async def test_a_device_is_deleted_only_by_its_owner_unless_the_token_is_dead(
    mongo_client: AsyncMongoClient[Any],
) -> None:
    repo = MongoDeviceRepository()
    owner, other = uuid4(), uuid4()
    await repo.upsert(_device(owner))
    await repo.upsert(_device(owner, "token-2"))

    await repo.delete(other, "token-1")
    assert len(await repo.list_by_user(owner)) == 2

    await repo.delete(owner, "token-1")
    await repo.delete(owner, "token-1")
    assert [d.token for d in await repo.list_by_user(owner)] == ["token-2"]

    await repo.delete_token("token-2")
    assert await repo.list_by_user(owner) == []


async def test_settings_and_the_sent_mark_are_kept_apart(
    mongo_client: AsyncMongoClient[Any],
) -> None:
    repo = MongoSettingsRepository()
    on, off = uuid4(), uuid4()
    assert await repo.find(on) is None

    await repo.save(NotificationSettings(user_id=on, enabled=True, hour=7))
    await repo.save(NotificationSettings(user_id=off, enabled=False))
    await repo.mark_sent(on, "2026-12-16")

    # Saving again (even from a stale copy that never saw the mark) keeps it.
    await repo.save(
        NotificationSettings(user_id=on, enabled=True, hour=21, default_remind="week_before")
    )

    stored = await repo.find(on)
    assert stored == NotificationSettings(
        user_id=on,
        enabled=True,
        hour=21,
        default_remind="week_before",
        last_sent_on="2026-12-16",
    )
    assert [s.user_id for s in await repo.list_enabled()] == [on]
    assert (await repo.find(off)) == NotificationSettings(user_id=off)


async def test_documents_written_before_remind_existed_read_as_the_day_before(
    mongo_client: AsyncMongoClient[Any],
) -> None:
    user_id = uuid4()
    await SubscriptionDocument.get_pymongo_collection().insert_one(
        {
            "_id": "old-subscription",
            "user_id": str(user_id),
            "name": "Netflix",
            "amount": 89_900,
            "currency": "COP",
            "frequency": "monthly",
            "first_charge_on": "2026-01-17",
            "source_type": "account",
            "source_id": "nequi",
            "category_id": None,
            "icon": "device-tv",
            "color": "coral",
            "active": True,
            "created_at": NOW,
        }
    )
    await LoanDocument.get_pymongo_collection().insert_one(
        {
            "_id": "old-loan",
            "user_id": str(user_id),
            "name": "Hipoteca",
            "bank": "",
            "kind": "fixed",
            "rate_ea": 0.112,
            "inflation_ea": 0,
            "balance": 142_350_000,
            "as_of": "2026-12-01",
            "payment": 1_634_720.4,
            "insurance": 86_000,
            "pay_day": 5,
            "extra_monthly": 0,
            "adjusted_on": None,
            "prepayments": [],
            "created_at": NOW,
        }
    )
    subscriptions = MongoSubscriptionRepository()
    loans = MongoLoanRepository()

    [subscription] = await subscriptions.list_by_user(user_id)
    [loan] = await loans.list_by_user(user_id)
    assert (subscription.remind, loan.remind) == ("day_before", "day_before")

    # A change of notice is stored, and the reminder reads it with the charge days.
    await subscriptions.save(subscription.with_changes(remind="week_before"))
    await loans.save(loan.with_changes(remind="none"))
    assert (await loans.list_by_user(user_id))[0].remind == "none"

    schedules = await SubscriptionsScheduleReader(subscriptions).schedules(
        user_id, "2026-12-16", "2026-12-23"
    )
    assert [(s.name, s.remind, s.charge_dates) for s in schedules] == [
        ("Netflix", "week_before", ("2026-12-17",))
    ]
