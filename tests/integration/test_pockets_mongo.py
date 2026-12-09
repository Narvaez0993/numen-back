"""Pockets and scoped caps against a real MongoDB.

The unit tests answer "does the rule hold"; these answer what only the store can: that the
aggregations group in Mongo (all time, bounded, per account), that a user's pockets are
tenant-scoped, that the partial index exists and is the one a pocket query uses, and that
the unique index lets several pocket and account caps live side by side while still
refusing a second cap on the same thing.
"""

from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

import pytest
from pymongo import AsyncMongoClient
from pymongo.errors import DuplicateKeyError

from src.modules.accounts.adapters.outbound.persistence.documents.pocket_document import (
    PocketDocument,
)
from src.modules.accounts.adapters.outbound.persistence.repositories.mongo_account_repository import (  # noqa: E501
    MongoAccountRepository,
)
from src.modules.accounts.adapters.outbound.persistence.repositories.mongo_credit_card_repository import (  # noqa: E501
    MongoCreditCardRepository,
)
from src.modules.accounts.adapters.outbound.persistence.repositories.mongo_pocket_repository import (  # noqa: E501
    MongoPocketRepository,
)
from src.modules.accounts.adapters.outbound.spend.movements_pocket_spend_reader import (
    MovementsPocketSpendReader,
)
from src.modules.accounts.application.dto.accounts_overview import AccountsOverviewInputDTO
from src.modules.accounts.application.use_cases.get_accounts_overview import (
    GetAccountsOverviewUseCase,
)
from src.modules.budgets.adapters.outbound.persistence.documents.budget_document import (
    BudgetDocument,
)
from src.modules.budgets.adapters.outbound.persistence.repositories.mongo_budget_repository import (
    MongoBudgetRepository,
)
from src.modules.budgets.domain.entities.budget import Budget
from src.modules.movements.adapters.outbound.persistence.documents.movement_document import (
    MovementDocument,
)
from src.modules.movements.adapters.outbound.persistence.repositories.mongo_movement_repository import (  # noqa: E501
    MongoMovementRepository,
)
from src.modules.movements.application.ports.movement_repository import MovementQuery
from src.modules.movements.application.use_cases.get_pocket_spend import GetPocketSpendUseCase
from src.modules.movements.domain.entities.movement import Movement, SourceRef
from tests.unit.accounts.fakes import make_account, make_pocket
from tests.unit.movements.fakes import FIXED_NOW


def expense(
    user_id: UUID,
    *,
    source_id: str = "nequi",
    pocket_id: str | None = None,
    amount: int = 10_000,
    occurred_on: str = "2026-07-10",
    source_type: str = "account",
) -> Movement:
    return Movement.create(
        user_id=user_id,
        type="expense",
        description="Café",
        amount=amount,
        currency="COP",
        source=SourceRef(type=source_type, id=source_id),  # type: ignore[arg-type]
        destination=None,
        category_id=None,
        occurred_on=occurred_on,
        captured_via="manual",
        created_at=FIXED_NOW,
        pocket_id=pocket_id,
    )


@pytest.mark.asyncio
async def test_a_pockets_spend_is_grouped_in_the_store_with_optional_bounds(
    mongo_client: AsyncMongoClient[Any],
) -> None:
    repository = MongoMovementRepository()
    user_id = uuid4()
    other_user = uuid4()
    for movement in (
        expense(user_id, pocket_id="mes", amount=10_000, occurred_on="2026-06-30"),
        expense(user_id, pocket_id="mes", amount=20_000, occurred_on="2026-07-10"),
        expense(user_id, pocket_id="ahorro", amount=5_000, occurred_on="2026-07-11"),
        expense(user_id, amount=99_000),  # no pocket: in nobody's balance
        expense(other_user, pocket_id="mes", amount=777_000),  # someone else's, same id
    ):
        await repository.save(movement)

    all_time = await repository.spend_by_pocket(user_id, None, None)
    july = await repository.spend_by_pocket(user_id, "2026-07-01", "2026-07-31")
    only_after = await repository.spend_by_pocket(user_id, "2026-07-01", None)
    narrowed = await repository.spend_by_pocket(user_id, None, None, ["ahorro"])

    assert {(p.pocket_id, p.spent, p.count) for p in all_time} == {
        ("mes", 30_000, 2),
        ("ahorro", 5_000, 1),
    }
    assert [p.pocket_id for p in all_time] == ["mes", "ahorro"]  # biggest first
    assert {p.pocket_id: p.spent for p in july} == {"mes": 20_000, "ahorro": 5_000}
    assert {p.pocket_id: p.spent for p in only_after} == {"mes": 20_000, "ahorro": 5_000}
    assert [p.pocket_id for p in narrowed] == ["ahorro"]


@pytest.mark.asyncio
async def test_an_income_never_counts_as_a_pockets_spend(
    mongo_client: AsyncMongoClient[Any],
) -> None:
    repository = MongoMovementRepository()
    user_id = uuid4()
    income = expense(user_id, pocket_id="mes", amount=50_000)
    await repository.save(income)
    await MovementDocument.find_one(MovementDocument.id == income.id).update(
        {"$set": {"type": "income"}}
    )

    assert await repository.spend_by_pocket(user_id, None, None) == []


@pytest.mark.asyncio
async def test_an_accounts_spend_counts_only_what_was_paid_from_it(
    mongo_client: AsyncMongoClient[Any],
) -> None:
    repository = MongoMovementRepository()
    user_id = uuid4()
    for movement in (
        expense(user_id, source_id="nequi", amount=10_000),
        expense(user_id, source_id="nequi", pocket_id="mes", amount=15_000),
        expense(user_id, source_id="efectivo", amount=3_000),
        expense(user_id, source_id="visa", source_type="credit_card", amount=70_000),
        expense(user_id, source_id="nequi", amount=1_000, occurred_on="2026-06-30"),
        expense(uuid4(), source_id="nequi", amount=500_000),
    ):
        await repository.save(movement)

    rows = await repository.spend_by_account(user_id, "2026-07-01", "2026-07-31")

    assert [(a.account_id, a.spent, a.count) for a in rows] == [
        ("nequi", 25_000, 2),
        ("efectivo", 3_000, 1),
    ]


@pytest.mark.asyncio
async def test_the_listing_filters_by_pocket_and_the_pocket_survives_an_edit(
    mongo_client: AsyncMongoClient[Any],
) -> None:
    repository = MongoMovementRepository()
    user_id = uuid4()
    inside = expense(user_id, pocket_id="mes")
    await repository.save(inside)
    await repository.save(expense(user_id))

    found = await repository.search(MovementQuery(user_id=user_id, pocket_id="mes"))
    assert [m.id for m in found] == [inside.id]

    await repository.save(inside.with_updates(clear_pocket=True))
    stored = await repository.find(user_id, inside.id)
    assert stored is not None
    assert stored.pocket_id is None
    assert await repository.search(MovementQuery(user_id=user_id, pocket_id="mes")) == []


@pytest.mark.asyncio
async def test_the_pocket_index_is_partial_and_serves_the_pocket_query(
    mongo_client: AsyncMongoClient[Any],
) -> None:
    indexes = await MovementDocument.get_pymongo_collection().index_information()

    index = indexes["ix_user_pocket"]
    assert index["key"] == [("user_id", 1), ("pocket_id", 1), ("occurred_on", -1)]
    assert index["partialFilterExpression"] == {"pocket_id": {"$type": "string"}}

    repository = MongoMovementRepository()
    user_id = uuid4()
    await repository.save(expense(user_id, pocket_id="mes"))
    plan = (
        await MovementDocument.get_pymongo_collection()
        .find({"user_id": str(user_id), "type": "expense", "pocket_id": {"$type": "string"}})
        .explain()
    )
    assert "ix_user_pocket" in str(plan["queryPlanner"]["winningPlan"])


@pytest.mark.asyncio
async def test_pockets_are_tenant_scoped_and_die_with_their_account(
    mongo_client: AsyncMongoClient[Any],
) -> None:
    repository = MongoPocketRepository()
    user_id, other_user = uuid4(), uuid4()
    mes = make_pocket(user_id, "nequi", allocated=100_000)
    ahorro = make_pocket(user_id, "nequi", name="Ahorro", allocated=50_000)
    propinas = make_pocket(user_id, "efectivo", name="Propinas")
    intruso = make_pocket(other_user, "nequi", name="Ajeno")
    for pocket in (mes, ahorro, propinas, intruso):
        await repository.save(pocket)

    assert {p.id for p in await repository.list_by_user(user_id)} == {
        mes.id,
        ahorro.id,
        propinas.id,
    }
    assert {p.id for p in await repository.list_by_account(user_id, "nequi")} == {
        mes.id,
        ahorro.id,
    }
    assert await repository.find(other_user, mes.id) is None

    await repository.save(mes.with_updates(name="Mercado", move=25_000))
    renamed = await repository.find(user_id, mes.id)
    assert renamed is not None
    assert (renamed.name, renamed.allocated) == ("Mercado", 125_000)

    await repository.delete_by_account(user_id, "nequi")
    assert [p.id for p in await repository.list_by_user(user_id)] == [propinas.id]
    assert [p.id for p in await repository.list_by_user(other_user)] == [intruso.id]

    await repository.delete(other_user, propinas.id)  # not theirs: nothing happens
    assert await repository.find(user_id, propinas.id) is not None


@pytest.mark.asyncio
async def test_the_overview_derives_balance_and_free_from_the_real_expenses(
    mongo_client: AsyncMongoClient[Any],
) -> None:
    user_id = uuid4()
    accounts = MongoAccountRepository()
    pockets = MongoPocketRepository()
    movements = MongoMovementRepository()
    account = make_account(user_id, balance=900_000)
    await accounts.save(account)
    pocket = make_pocket(user_id, account.id, allocated=300_000)
    await pockets.save(pocket)
    await movements.save(
        expense(user_id, source_id=account.id, pocket_id=pocket.id, amount=100_000)
    )
    await movements.save(
        expense(
            user_id,
            source_id=account.id,
            pocket_id=pocket.id,
            amount=40_000,
            occurred_on="2025-01-01",  # a year ago: a pocket's balance is all time
        )
    )

    overview = await GetAccountsOverviewUseCase(
        account_repository=accounts,
        credit_card_repository=MongoCreditCardRepository(),
        pocket_repository=pockets,
        pocket_spend_reader=MovementsPocketSpendReader(
            get_pocket_spend=GetPocketSpendUseCase(movement_repository=movements)
        ),
    ).execute(AccountsOverviewInputDTO(user_id=user_id, currency="COP"))

    [view] = overview.accounts
    [row] = view.pockets
    assert (row.allocated, row.spent, row.balance) == (300_000, 140_000, 160_000)
    assert view.free == 900_000 - 160_000


def budget(user_id: UUID, **refs: str | None) -> Budget:
    return Budget.create(
        user_id=user_id,
        scope=refs.pop("scope"),  # type: ignore[arg-type]
        category_id=refs.get("category_id"),
        pocket_id=refs.get("pocket_id"),
        account_id=refs.get("account_id"),
        target=100_000,
        since="2026-07",
        created_at=datetime.now(UTC),
    )


@pytest.mark.asyncio
async def test_the_unique_index_lets_several_scoped_caps_live_side_by_side(
    mongo_client: AsyncMongoClient[Any],
) -> None:
    repository = MongoBudgetRepository()
    user_id = uuid4()
    for cap in (
        budget(user_id, scope="global"),
        budget(user_id, scope="category", category_id="mercado"),
        budget(user_id, scope="category", category_id="cafe"),
        budget(user_id, scope="pocket", pocket_id="mes"),
        budget(user_id, scope="pocket", pocket_id="ahorro"),
        budget(user_id, scope="account", account_id="nequi"),
        budget(user_id, scope="account", account_id="efectivo"),
    ):
        await repository.save(cap)

    stored = await repository.list_by_user(user_id)

    assert len(stored) == 7
    assert {(c.scope, c.pocket_id, c.account_id) for c in stored if c.scope != "category"} == {
        ("global", None, None),
        ("pocket", "mes", None),
        ("pocket", "ahorro", None),
        ("account", None, "nequi"),
        ("account", None, "efectivo"),
    }


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "refs",
    [
        {"scope": "global"},
        {"scope": "category", "category_id": "mercado"},
        {"scope": "pocket", "pocket_id": "mes"},
        {"scope": "account", "account_id": "nequi"},
    ],
)
async def test_the_unique_index_refuses_a_second_cap_on_the_same_thing(
    mongo_client: AsyncMongoClient[Any], refs: dict[str, str | None]
) -> None:
    repository = MongoBudgetRepository()
    user_id = uuid4()
    await repository.save(budget(user_id, **refs))

    with pytest.raises(DuplicateKeyError):
        await repository.save(budget(user_id, **refs))

    # Another user may watch the very same thing.
    await repository.save(budget(uuid4(), **refs))


@pytest.mark.asyncio
async def test_the_legacy_index_is_gone_from_a_fresh_database(
    mongo_client: AsyncMongoClient[Any],
) -> None:
    """Beanie only ever adds indexes: databases that already have the old one need
    `migrations/0001_budgets_scope_ref_index.py`."""
    indexes = await BudgetDocument.get_pymongo_collection().index_information()

    assert "ux_user_scope_category" not in indexes
    assert "ux_user_scope_ref" in indexes
    assert PocketDocument.get_pymongo_collection().name == "pockets"


@pytest.mark.asyncio
async def test_the_migration_swaps_the_legacy_index_and_is_idempotent(
    mongo_client: AsyncMongoClient[Any],
) -> None:
    import importlib.util
    from pathlib import Path

    spec = importlib.util.spec_from_file_location(
        "budgets_scope_ref_index",
        Path(__file__).parents[2] / "migrations" / "0001_budgets_scope_ref_index.py",
    )
    assert spec is not None
    assert spec.loader is not None
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)

    collection = BudgetDocument.get_pymongo_collection()
    await collection.drop_index("ux_user_scope_ref")
    await collection.create_index(
        [("user_id", 1), ("scope", 1), ("category_id", 1)],
        name="ux_user_scope_category",
        unique=True,
    )

    first = await migration.migrate(collection)
    second = await migration.migrate(collection)

    indexes = await collection.index_information()
    assert "ux_user_scope_category" not in indexes
    assert "ux_user_scope_ref" in indexes
    assert first == ["ensured ux_user_scope_ref", "dropped ux_user_scope_category"]
    assert second == ["ensured ux_user_scope_ref"]
