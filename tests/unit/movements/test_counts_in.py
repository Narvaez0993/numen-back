"""An income can count in the month after its date («Cuenta en el mes siguiente»).

A salary paid on the 24th is really next month's money. The mark never moves the date nor
the account balance — only which month's income total the money lands in. Create and edit
validate it, the listing finds the early arrivals, and the totals read it (checked here on
the in-memory repository and, for the real aggregation, against Mongo in the integration
suite).
"""

import pytest

from src.modules.movements.adapters.outbound.persistence.repositories.mongo_movement_repository import (  # noqa: E501
    MongoMovementRepository,
    _month_before_start,
)
from src.modules.movements.application.dto.list_movements import ListMovementsInputDTO
from src.modules.movements.application.dto.movement_commands import UpdateMovementInputDTO
from src.modules.movements.application.dto.movement_summary import SummarizeMovementsInputDTO
from src.modules.movements.application.services.movement_references import MovementReferences
from src.modules.movements.application.use_cases.create_movement import CreateMovementUseCase
from src.modules.movements.application.use_cases.list_movements import ListMovementsUseCase
from src.modules.movements.application.use_cases.summarize_movements import (
    SummarizeMovementsUseCase,
)
from src.modules.movements.application.use_cases.update_movement import UpdateMovementUseCase
from src.modules.movements.domain.errors import InvalidMovementError

from .fakes import (
    FakeCategoryLookup,
    FakePocketLookup,
    FakeSourceLedger,
    FixedClock,
    ImmediateUnitOfWork,
    InMemoryIdempotencyStore,
    InMemoryMovementRepository,
    new_user_id,
)
from .helpers import create_input

USER = new_user_id()


class Stack:
    def __init__(self) -> None:
        self.ledger = FakeSourceLedger(
            accounts={"nequi": 1_000_000, "efectivo": 100_000}, cards={"visa": 0}
        )
        self.repository = InMemoryMovementRepository()
        references = MovementReferences(
            source_ledger=self.ledger,
            category_lookup=FakeCategoryLookup(),
            pocket_lookup=FakePocketLookup({}),
        )
        self.create = CreateMovementUseCase(
            movement_repository=self.repository,
            source_ledger=self.ledger,
            references=references,
            idempotency_store=InMemoryIdempotencyStore(),
            unit_of_work=ImmediateUnitOfWork(),
            clock=FixedClock(),
        )
        self.update = UpdateMovementUseCase(
            movement_repository=self.repository,
            source_ledger=self.ledger,
            references=references,
            unit_of_work=ImmediateUnitOfWork(),
            clock=FixedClock(),
        )

    async def income(self, **overrides):
        payload = {
            "type": "income",
            "description": "Salario",
            "category_id": "salario",
            "amount": 3_000_000,
            "occurred_on": "2026-07-24",
        }
        payload.update(overrides)
        return await self.create.execute(create_input(USER, **payload))

    async def edit(self, movement_id: str, **fields):
        return await self.update.execute(
            UpdateMovementInputDTO(user_id=USER, movement_id=movement_id, **fields)
        )


# -- creating ------------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_an_income_can_count_in_the_month_after_its_date() -> None:
    stack = Stack()

    movement = await stack.income(counts_in="2026-08")

    assert movement.counts_in == "2026-08"
    # The date and the money stay put: the account has it from the real day.
    assert movement.occurred_on == "2026-07-24"
    assert stack.ledger.accounts["nequi"] == 4_000_000


@pytest.mark.asyncio
async def test_the_next_month_of_december_is_january_of_the_next_year() -> None:
    movement = await Stack().income(occurred_on="2025-12-28", counts_in="2026-01")

    assert movement.counts_in == "2026-01"


@pytest.mark.asyncio
async def test_the_mark_is_optional() -> None:
    assert (await Stack().income()).counts_in is None


@pytest.mark.asyncio
async def test_naming_the_month_of_its_own_date_is_no_mark() -> None:
    assert (await Stack().income(counts_in="2026-07")).counts_in is None


@pytest.mark.asyncio
@pytest.mark.parametrize("overrides", [{}, {"type": "transfer", "category_id": None}])
async def test_an_expense_or_a_transfer_cannot_count_in_another_month(overrides) -> None:
    extra = (
        {"destination_type": "account", "destination_id": "efectivo"}
        if overrides.get("type") == "transfer"
        else {}
    )
    with pytest.raises(InvalidMovementError) as error:
        await Stack().create.execute(create_input(USER, counts_in="2026-08", **overrides, **extra))

    assert error.value.http_status == 422


@pytest.mark.asyncio
@pytest.mark.parametrize("month", ["2026-09", "2026-06", "2027-08", "2026-13", "agosto", "2026-8"])
async def test_any_month_but_the_next_one_is_refused(month: str) -> None:
    with pytest.raises(InvalidMovementError):
        await Stack().income(counts_in=month)


# -- editing -------------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_an_edit_can_set_the_mark() -> None:
    stack = Stack()
    created = await stack.income()

    updated = await stack.edit(created.id, counts_in="2026-08")

    assert updated.counts_in == "2026-08"


@pytest.mark.asyncio
async def test_an_explicit_clear_removes_the_mark() -> None:
    stack = Stack()
    created = await stack.income(counts_in="2026-08")

    updated = await stack.edit(created.id, clear_counts_in=True)

    assert updated.counts_in is None


@pytest.mark.asyncio
async def test_an_edit_that_does_not_mention_the_mark_keeps_it() -> None:
    stack = Stack()
    created = await stack.income(counts_in="2026-08")

    updated = await stack.edit(created.id, description="Nómina")

    assert updated.counts_in == "2026-08"


@pytest.mark.asyncio
async def test_a_new_date_in_the_same_month_keeps_the_mark() -> None:
    stack = Stack()
    created = await stack.income(counts_in="2026-08")

    updated = await stack.edit(created.id, occurred_on="2026-07-22")

    assert updated.counts_in == "2026-08"


@pytest.mark.asyncio
async def test_a_date_that_strands_the_mark_clears_it() -> None:
    stack = Stack()
    created = await stack.income(counts_in="2026-08")

    updated = await stack.edit(created.id, occurred_on="2026-06-28")

    assert updated.counts_in is None
    assert updated.occurred_on == "2026-06-28"


@pytest.mark.asyncio
async def test_a_new_date_with_a_new_valid_mark_in_the_same_edit_wins() -> None:
    stack = Stack()
    created = await stack.income(counts_in="2026-08")

    updated = await stack.edit(created.id, occurred_on="2026-06-28", counts_in="2026-07")

    assert (updated.occurred_on, updated.counts_in) == ("2026-06-28", "2026-07")


@pytest.mark.asyncio
async def test_an_edit_cannot_set_a_wrong_month() -> None:
    stack = Stack()
    created = await stack.income()

    with pytest.raises(InvalidMovementError):
        await stack.edit(created.id, counts_in="2026-10")


@pytest.mark.asyncio
async def test_an_expense_cannot_be_marked_by_an_edit() -> None:
    stack = Stack()
    created = await stack.create.execute(create_input(USER, occurred_on="2026-07-24"))

    with pytest.raises(InvalidMovementError):
        await stack.edit(created.id, counts_in="2026-08")


# -- listing «Llegó antes» ------------------------------------------------------------------


@pytest.mark.asyncio
async def test_counted_in_lists_only_the_incomes_marked_for_that_month() -> None:
    stack = Stack()
    marked = await stack.income(counts_in="2026-08")
    await stack.income(description="Otro mes", occurred_on="2026-06-26", counts_in="2026-07")
    await stack.income(description="Sin marca")
    await stack.create.execute(create_input(USER, occurred_on="2026-07-24"))
    listing = ListMovementsUseCase(movement_repository=stack.repository)

    output = await listing.execute(ListMovementsInputDTO(user_id=USER, counted_in="2026-08"))

    assert [m.id for m in output.movements] == [marked.id]
    assert output.movements[0].counts_in == "2026-08"


@pytest.mark.asyncio
async def test_counted_in_ignores_the_date_bounds() -> None:
    stack = Stack()
    marked = await stack.income(counts_in="2026-08")
    listing = ListMovementsUseCase(movement_repository=stack.repository)

    output = await listing.execute(
        ListMovementsInputDTO(
            user_id=USER, counted_in="2026-08", date_from="2026-08-01", date_to="2026-08-31"
        )
    )

    assert [m.id for m in output.movements] == [marked.id]


@pytest.mark.asyncio
async def test_counted_in_must_be_a_month() -> None:
    listing = ListMovementsUseCase(movement_repository=InMemoryMovementRepository())

    with pytest.raises(InvalidMovementError):
        await listing.execute(ListMovementsInputDTO(user_id=USER, counted_in="2026-8"))


# -- totals --------------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_a_marked_income_counts_in_the_next_month_and_not_in_its_own() -> None:
    stack = Stack()
    await stack.income(counts_in="2026-08")
    await stack.income(description="Freelance", amount=500_000, occurred_on="2026-07-05")
    summarize = SummarizeMovementsUseCase(movement_repository=stack.repository)

    july = await summarize.execute(
        SummarizeMovementsInputDTO(user_id=USER, date_from="2026-07-01", date_to="2026-07-31")
    )
    august = await summarize.execute(
        SummarizeMovementsInputDTO(user_id=USER, date_from="2026-08-01", date_to="2026-08-31")
    )

    assert july.income_total == 500_000
    assert august.income_total == 3_000_000


# -- the Mongo aggregation, as far as it is testable without Mongo --------------------------


def test_the_month_before_a_date_starts_on_its_first_day() -> None:
    assert _month_before_start("2026-03-15") == "2026-02-01"
    assert _month_before_start("2026-01-01") == "2025-12-01"


def test_the_totals_pipeline_widens_the_index_match_and_filters_by_effective_date() -> None:
    pipeline = MongoMovementRepository._totals_pipeline(USER, "2026-08-01", "2026-08-31")

    first, add_fields, second, group = pipeline
    # The index-backed match goes one month back so a marked income is not lost...
    assert first["$match"]["occurred_on"] == {"$gte": "2026-07-01", "$lte": "2026-08-31"}
    # ...and the effective date (counts_in + "-01" for a marked income) decides the rest.
    assert "$concat" in str(add_fields["$addFields"]["_effective_on"])
    assert second["$match"]["_effective_on"] == {"$gte": "2026-08-01", "$lte": "2026-08-31"}
    assert group["$group"]["_id"] == "$type"
