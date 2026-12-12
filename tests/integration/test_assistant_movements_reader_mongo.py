"""The assistant's `MovementsReader.list` against a real MongoDB.

The stories tell a purchase from a subscription's charge, a pocket's expense from an
account's, and an income that counts in the month after its date — all of it rides on
fields this read must carry across from the movements module untouched.
"""

from typing import Any
from uuid import UUID, uuid4

import pytest
from pymongo import AsyncMongoClient

from src.modules.assistant.adapters.outbound.movements.movements_movements_reader import (
    MovementsMovementsReader,
)
from src.modules.movements.adapters.outbound.persistence.repositories.mongo_movement_repository import (  # noqa: E501
    MongoMovementRepository,
)
from src.modules.movements.application.use_cases.get_daily_spend import GetDailySpendUseCase
from src.modules.movements.application.use_cases.get_overall_top_merchants import (
    GetOverallTopMerchantsUseCase,
)
from src.modules.movements.application.use_cases.list_movements import ListMovementsUseCase
from src.modules.movements.application.use_cases.summarize_movements import (
    SummarizeMovementsUseCase,
)
from src.modules.movements.domain.entities.movement import (
    Movement,
    MovementType,
    SourceRef,
)
from tests.unit.movements.fakes import FIXED_NOW


def _movement(
    user_id: UUID,
    type: MovementType,
    amount: int,
    occurred_on: str,
    *,
    description: str = "Compra",
    category_id: str | None = None,
    source: SourceRef | None = None,
    destination: SourceRef | None = None,
    subscription_id: str | None = None,
    pocket_id: str | None = None,
    counts_in: str | None = None,
) -> Movement:
    return Movement.create(
        user_id=user_id,
        type=type,
        description=description,
        amount=amount,
        currency="COP",
        source=source or SourceRef(type="account", id="acc-nequi"),
        destination=destination,
        category_id=category_id,
        occurred_on=occurred_on,
        captured_via="manual",
        created_at=FIXED_NOW,
        subscription_id=subscription_id,
        pocket_id=pocket_id,
        counts_in=counts_in,
    )


def _reader() -> MovementsMovementsReader:
    repository = MongoMovementRepository()
    return MovementsMovementsReader(
        summarize_movements=SummarizeMovementsUseCase(movement_repository=repository),
        list_movements=ListMovementsUseCase(movement_repository=repository),
        get_top_merchants=GetOverallTopMerchantsUseCase(movement_repository=repository),
        get_daily_spend=GetDailySpendUseCase(movement_repository=repository),
    )


@pytest.mark.asyncio
async def test_the_listing_carries_what_the_stories_tell_apart(
    mongo_client: AsyncMongoClient[Any],
) -> None:
    repository = MongoMovementRepository()
    user_id = uuid4()
    coffee = _movement(user_id, "expense", 4_000, "2026-11-03", description="Tinto")
    netflix = _movement(
        user_id, "expense", 44_900, "2026-11-08", description="Netflix", subscription_id="sub-1"
    )
    outing = _movement(
        user_id, "expense", 88_000, "2026-11-14", category_id="comida", pocket_id="pk-salidas"
    )
    on_card = _movement(
        user_id, "expense", 52_000, "2026-11-20", source=SourceRef(type="credit_card", id="visa")
    )
    card_payment = _movement(
        user_id,
        "transfer",
        300_000,
        "2026-11-25",
        destination=SourceRef(type="credit_card", id="visa"),
    )
    salary = _movement(user_id, "income", 3_500_000, "2026-11-28", counts_in="2026-12")
    elsewhere = _movement(user_id, "expense", 9_999, "2026-10-31")
    someone_else = _movement(uuid4(), "expense", 1_000, "2026-11-10")
    for movement in (
        coffee,
        netflix,
        outing,
        on_card,
        card_payment,
        salary,
        elsewhere,
        someone_else,
    ):
        await repository.save(movement)

    reader = _reader()
    expenses = await reader.list(user_id, "2026-11-01", "2026-11-30", "expense")
    incomes = await reader.list(user_id, "2026-11-01", "2026-11-30", "income")
    everything = await reader.list(user_id, "2026-11-01", "2026-11-30")

    # Newest first, only this user's expenses of the range: no transfer (the card
    # payment), no income, nothing from October.
    assert [r.id for r in expenses] == [on_card.id, outing.id, netflix.id, coffee.id]
    by_id = {r.id: r for r in expenses}
    assert by_id[netflix.id].subscription_id == "sub-1"
    assert (by_id[outing.id].pocket_id, by_id[outing.id].category_id) == ("pk-salidas", "comida")
    assert (by_id[on_card.id].source_type, by_id[on_card.id].source_id) == ("credit_card", "visa")
    assert by_id[coffee.id].description == "Tinto"
    assert [(r.id, r.counts_in) for r in incomes] == [(salary.id, "2026-12")]
    assert {r.type for r in everything} == {"expense", "income", "transfer"}
