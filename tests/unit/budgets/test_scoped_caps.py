"""Caps on a pocket and on an account, next to the ones on a category.

A cap watches **one thing** and there is one per thing: the plan counts everything watched
together, the store refuses a second cap on the same pocket or account, and the snapshot
only lists the caps whose pocket or account still exists.
"""

import pytest

from src.modules.budgets.application.dto.budget_commands import BudgetsSnapshotInputDTO
from src.modules.budgets.application.use_cases.get_budgets_snapshot import (
    GetBudgetsSnapshotUseCase,
)
from src.modules.budgets.domain.entities.budget import Budget
from src.modules.budgets.domain.errors import (
    BudgetAccountNotFoundError,
    BudgetAlreadyExistsError,
    BudgetLimitReachedError,
    BudgetPocketNotFoundError,
    InvalidBudgetError,
)

from .fakes import (
    CURRENCY,
    DAYS_ELAPSED,
    TODAY,
    TOTAL_DAYS,
    FakeAccountReader,
    FakeBudgetRepository,
    FakePocketReader,
    FakeSpendReader,
    account_spend,
    budget,
    new_user_id,
    pocket_spend,
    spend,
)
from .test_crud import FREE_CATEGORY_LIMIT, create, creator

# -- creating ------------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_a_pocket_cap_carries_its_pocket_and_nothing_else() -> None:
    output = await create(
        creator(FakeBudgetRepository()),
        user_id=new_user_id(),
        scope="pocket",
        pocket_id="bolsillo-mes",
        # Handed along but not this scope's reference: dropped, a row watches one thing.
        category_id="mercado",
        account_id="nequi",
        target=300_000,
    )

    assert (output.scope, output.pocket_id) == ("pocket", "bolsillo-mes")
    assert output.category_id is None
    assert output.account_id is None


@pytest.mark.asyncio
async def test_an_account_cap_carries_its_account_and_nothing_else() -> None:
    output = await create(
        creator(FakeBudgetRepository()),
        user_id=new_user_id(),
        scope="account",
        account_id="nequi",
        pocket_id="bolsillo-mes",
    )

    assert (output.scope, output.account_id) == ("account", "nequi")
    assert output.pocket_id is None


@pytest.mark.asyncio
async def test_a_pocket_cap_needs_a_pocket_and_an_account_cap_an_account() -> None:
    with pytest.raises(InvalidBudgetError):
        await create(creator(FakeBudgetRepository()), user_id=new_user_id(), scope="pocket")
    with pytest.raises(InvalidBudgetError):
        await create(creator(FakeBudgetRepository()), user_id=new_user_id(), scope="account")


@pytest.mark.asyncio
async def test_a_pocket_that_does_not_exist_says_so_with_its_own_code() -> None:
    with pytest.raises(BudgetPocketNotFoundError) as error:
        await create(
            creator(FakeBudgetRepository()),
            user_id=new_user_id(),
            scope="pocket",
            pocket_id="fantasma",
        )

    assert error.value.code == "budgets.unknown_pocket"


@pytest.mark.asyncio
async def test_an_account_that_does_not_exist_says_so_with_its_own_code() -> None:
    with pytest.raises(BudgetAccountNotFoundError) as error:
        await create(
            creator(FakeBudgetRepository()),
            user_id=new_user_id(),
            scope="account",
            account_id="fantasma",
        )

    assert error.value.code == "budgets.unknown_account"


@pytest.mark.asyncio
async def test_one_cap_per_pocket_and_one_per_account() -> None:
    user_id = new_user_id()
    repository = FakeBudgetRepository(
        [
            budget(user_id=user_id, scope="pocket", pocket_id="bolsillo-mes"),
            budget(user_id=user_id, scope="account", account_id="nequi"),
        ]
    )

    with pytest.raises(BudgetAlreadyExistsError):
        await create(creator(repository), user_id=user_id, scope="pocket", pocket_id="bolsillo-mes")
    with pytest.raises(BudgetAlreadyExistsError):
        await create(creator(repository), user_id=user_id, scope="account", account_id="nequi")


@pytest.mark.asyncio
async def test_two_pockets_can_each_have_their_cap() -> None:
    user_id = new_user_id()
    repository = FakeBudgetRepository(
        [budget(user_id=user_id, scope="pocket", pocket_id="bolsillo-mes")]
    )

    output = await create(
        creator(repository), user_id=user_id, scope="pocket", pocket_id="bolsillo-ahorro"
    )

    assert output.pocket_id == "bolsillo-ahorro"


@pytest.mark.asyncio
async def test_a_pocket_and_an_account_with_the_same_id_are_different_things() -> None:
    """Ids of different kinds never clash: the scope is part of what identifies a cap."""
    user_id = new_user_id()
    repository = FakeBudgetRepository(
        [budget(user_id=user_id, scope="account", account_id="nequi")]
    )

    output = await create(
        creator(repository, pockets=FakePocketReader({"nequi": "nequi"})),
        user_id=user_id,
        scope="pocket",
        pocket_id="nequi",
    )

    assert output.scope == "pocket"


# -- the plan ------------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_free_counts_every_kind_of_cap_together() -> None:
    """Two things watched (a category and a pocket) is Free's limit: a third of ANY kind
    is the upsell, so the limit cannot be tripled by spreading it across kinds."""
    user_id = new_user_id()
    repository = FakeBudgetRepository(
        [
            budget(user_id=user_id, scope="category", category_id="mercado"),
            budget(user_id=user_id, scope="pocket", pocket_id="bolsillo-mes"),
        ]
    )
    assert FREE_CATEGORY_LIMIT == 2

    with pytest.raises(BudgetLimitReachedError):
        await create(creator(repository), user_id=user_id, scope="account", account_id="nequi")
    with pytest.raises(BudgetLimitReachedError):
        await create(
            creator(repository), user_id=user_id, scope="category", category_id="transporte"
        )


@pytest.mark.asyncio
async def test_the_global_cap_is_outside_the_limit_in_both_directions() -> None:
    user_id = new_user_id()
    repository = FakeBudgetRepository(
        [
            budget(user_id=user_id, scope="pocket", pocket_id="bolsillo-mes"),
            budget(user_id=user_id, scope="account", account_id="nequi"),
        ]
    )

    assert (await create(creator(repository), user_id=user_id)).scope == "global"

    # And an existing global cap does not use up a slot either.
    other = new_user_id()
    repository = FakeBudgetRepository(
        [
            budget(user_id=other),
            budget(user_id=other, scope="pocket", pocket_id="bolsillo-mes"),
        ]
    )
    output = await create(creator(repository), user_id=other, scope="account", account_id="nequi")
    assert output.scope == "account"


@pytest.mark.asyncio
async def test_plus_has_no_limit_across_kinds() -> None:
    user_id = new_user_id()
    repository = FakeBudgetRepository(
        [
            budget(user_id=user_id, scope="category", category_id="mercado"),
            budget(user_id=user_id, scope="pocket", pocket_id="bolsillo-mes"),
            budget(user_id=user_id, scope="account", account_id="nequi"),
        ]
    )

    output = await create(
        creator(repository),
        user_id=user_id,
        scope="account",
        account_id="bancolombia",
        tier="plus",
    )

    assert output.account_id == "bancolombia"


@pytest.mark.asyncio
async def test_a_cap_on_a_deleted_pocket_does_not_use_up_a_slot() -> None:
    """Its cap is hidden from every screen, so the user could never remove it to get
    under the limit."""
    user_id = new_user_id()
    repository = FakeBudgetRepository(
        [
            budget(user_id=user_id, scope="pocket", pocket_id="borrado"),
            budget(user_id=user_id, scope="account", account_id="cuenta-borrada"),
            budget(user_id=user_id, scope="category", category_id="mercado"),
        ]
    )

    output = await create(creator(repository), user_id=user_id, scope="account", account_id="nequi")

    assert output.account_id == "nequi"


# -- the entity ----------------------------------------------------------------------------


def test_the_entity_keeps_only_the_reference_of_its_scope() -> None:
    from datetime import UTC, datetime

    cap = Budget.create(
        user_id=new_user_id(),
        scope="pocket",
        category_id="mercado",
        pocket_id="bolsillo-mes",
        account_id="nequi",
        target=100_000,
        since="2026-07",
        created_at=datetime.now(UTC),
    )

    assert (cap.category_id, cap.pocket_id, cap.account_id) == (None, "bolsillo-mes", None)
    assert cap.retargeted(target=1, since="2026-08").pocket_id == "bolsillo-mes"


# -- the snapshot --------------------------------------------------------------------------


async def snapshot(
    repository: FakeBudgetRepository,
    spending: FakeSpendReader,
    user_id,
    *,
    pockets: FakePocketReader | None = None,
    accounts: FakeAccountReader | None = None,
):
    return await GetBudgetsSnapshotUseCase(
        budget_repository=repository,
        spend_reader=spending,
        pocket_reader=pockets or FakePocketReader(),
        account_reader=accounts or FakeAccountReader(),
    ).execute(BudgetsSnapshotInputDTO(user_id=user_id, currency=CURRENCY, today=TODAY))


@pytest.mark.asyncio
async def test_the_snapshot_adds_the_month_length_and_empty_lists() -> None:
    output = await snapshot(FakeBudgetRepository(), FakeSpendReader(), new_user_id())

    assert output.total_days == TOTAL_DAYS
    assert output.days_elapsed == DAYS_ELAPSED
    assert (output.pockets, output.accounts) == ([], [])


@pytest.mark.asyncio
async def test_the_pocket_caps_are_measured_with_their_account_and_count() -> None:
    user_id = new_user_id()
    repository = FakeBudgetRepository(
        [budget(user_id=user_id, scope="pocket", pocket_id="bolsillo-mes", target=300_000)]
    )
    spending = FakeSpendReader(by_pocket=[pocket_spend("bolsillo-mes", 260_000, 7)])

    output = await snapshot(repository, spending, user_id)

    [cap] = output.pockets
    assert (cap.pocket_id, cap.account_id, cap.count) == ("bolsillo-mes", "nequi", 7)
    assert (cap.spent, cap.remaining) == (260_000, 40_000)
    assert cap.used == pytest.approx(260_000 / 300_000)


@pytest.mark.asyncio
async def test_the_snapshot_says_when_a_cap_runs_out() -> None:
    """26 days elapsed, 260.000 spent: 10.000 a day, the 40.000 left last 4 more days."""
    user_id = new_user_id()
    repository = FakeBudgetRepository(
        [
            budget(user_id=user_id, scope="pocket", pocket_id="bolsillo-mes", target=300_000),
            budget(user_id=user_id, scope="account", account_id="nequi", target=9_000_000),
        ]
    )
    spending = FakeSpendReader(
        by_pocket=[pocket_spend("bolsillo-mes", 260_000)],
        by_account=[account_spend("nequi", 260_000)],
    )

    output = await snapshot(repository, spending, user_id)

    assert output.pockets[0].runs_out_on == "2026-07-30"
    assert output.accounts[0].runs_out_on is None  # lasts the month


@pytest.mark.asyncio
async def test_the_account_caps_count_what_was_paid_from_the_account() -> None:
    user_id = new_user_id()
    repository = FakeBudgetRepository(
        [budget(user_id=user_id, scope="account", account_id="nequi", target=1_000_000)]
    )
    spending = FakeSpendReader(by_account=[account_spend("nequi", 400_000, 12)])

    output = await snapshot(repository, spending, user_id)

    [cap] = output.accounts
    assert (cap.account_id, cap.spent, cap.count) == ("nequi", 400_000, 12)


@pytest.mark.asyncio
async def test_a_cap_with_nothing_spent_yet_is_zero_not_missing() -> None:
    user_id = new_user_id()
    repository = FakeBudgetRepository(
        [
            budget(user_id=user_id, scope="pocket", pocket_id="bolsillo-mes"),
            budget(user_id=user_id, scope="account", account_id="nequi"),
        ]
    )

    output = await snapshot(repository, FakeSpendReader(), user_id)

    assert (output.pockets[0].spent, output.pockets[0].count) == (0, 0)
    assert (output.accounts[0].spent, output.accounts[0].count) == (0, 0)


@pytest.mark.asyncio
async def test_each_list_comes_most_used_first() -> None:
    user_id = new_user_id()
    repository = FakeBudgetRepository(
        [
            budget(user_id=user_id, scope="pocket", pocket_id="bolsillo-mes", target=1_000_000),
            budget(user_id=user_id, scope="pocket", pocket_id="bolsillo-ahorro", target=1_000_000),
        ]
    )
    spending = FakeSpendReader(
        by_pocket=[pocket_spend("bolsillo-mes", 100_000), pocket_spend("bolsillo-ahorro", 800_000)]
    )

    output = await snapshot(repository, spending, user_id)

    assert [c.pocket_id for c in output.pockets] == ["bolsillo-ahorro", "bolsillo-mes"]


@pytest.mark.asyncio
async def test_the_account_list_is_ordered_the_same_way() -> None:
    user_id = new_user_id()
    repository = FakeBudgetRepository(
        [
            budget(user_id=user_id, scope="account", account_id="nequi", target=1_000_000),
            budget(user_id=user_id, scope="account", account_id="bancolombia", target=1_000_000),
        ]
    )
    spending = FakeSpendReader(
        by_account=[account_spend("nequi", 100_000), account_spend("bancolombia", 800_000)]
    )

    output = await snapshot(repository, spending, user_id)

    assert [c.account_id for c in output.accounts] == ["bancolombia", "nequi"]


@pytest.mark.asyncio
async def test_caps_whose_pocket_or_account_no_longer_exists_are_left_out() -> None:
    user_id = new_user_id()
    repository = FakeBudgetRepository(
        [
            budget(user_id=user_id, scope="pocket", pocket_id="bolsillo-mes"),
            budget(user_id=user_id, scope="pocket", pocket_id="borrado"),
            budget(user_id=user_id, scope="account", account_id="nequi"),
            budget(user_id=user_id, scope="account", account_id="cuenta-borrada"),
        ]
    )

    output = await snapshot(repository, FakeSpendReader(), user_id)

    assert [c.pocket_id for c in output.pockets] == ["bolsillo-mes"]
    assert [c.account_id for c in output.accounts] == ["nequi"]


@pytest.mark.asyncio
async def test_the_groupings_only_run_for_someone_who_has_such_a_cap() -> None:
    user_id = new_user_id()
    repository = FakeBudgetRepository(
        [budget(user_id=user_id, scope="category", category_id="mercado")]
    )
    spending = FakeSpendReader(by_category=[spend("mercado", 10_000)])

    await snapshot(repository, spending, user_id)

    assert spending.grouped == []


@pytest.mark.asyncio
async def test_the_categories_and_the_month_stay_as_they_were() -> None:
    user_id = new_user_id()
    repository = FakeBudgetRepository(
        [
            budget(user_id=user_id, target=3_000_000),
            budget(user_id=user_id, scope="category", category_id="mercado", target=400_000),
            budget(user_id=user_id, scope="pocket", pocket_id="bolsillo-mes"),
        ]
    )
    spending = FakeSpendReader(by_category=[spend("mercado", 356_000, 9)])

    output = await snapshot(repository, spending, user_id)

    assert output.month is not None
    assert [c.category_id for c in output.categories] == ["mercado"]
    assert output.categories[0].runs_out_on is not None
