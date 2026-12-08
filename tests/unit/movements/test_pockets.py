"""An expense can name the pocket of its source account it came out of.

The pocket is a plain id on the movement: it only validates (exists, is yours, belongs to
the very account the money leaves from) and it never moves money by itself — the account's
balance moves exactly as it does for any expense. A pocket's spending is then just a
grouping of these expenses, which is checked here against the in-memory repository and
against Mongo in the integration suite.
"""

import pytest

from src.modules.movements.application.dto.list_movements import ListMovementsInputDTO
from src.modules.movements.application.dto.movement_commands import UpdateMovementInputDTO
from src.modules.movements.application.dto.spend_breakdown import (
    AccountSpendInputDTO,
    PocketSpendInputDTO,
)
from src.modules.movements.application.services.movement_references import MovementReferences
from src.modules.movements.application.use_cases.create_movement import CreateMovementUseCase
from src.modules.movements.application.use_cases.get_account_spend import GetAccountSpendUseCase
from src.modules.movements.application.use_cases.get_pocket_spend import GetPocketSpendUseCase
from src.modules.movements.application.use_cases.list_movements import ListMovementsUseCase
from src.modules.movements.application.use_cases.update_movement import UpdateMovementUseCase
from src.modules.movements.domain.errors import InvalidMovementError, MovementPocketNotFoundError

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
    """`nequi` owns `mes`; `efectivo` owns `propinas`; `visa` is a card."""

    def __init__(self) -> None:
        self.ledger = FakeSourceLedger(
            accounts={"nequi": 1_000_000, "efectivo": 100_000}, cards={"visa": 0}
        )
        self.repository = InMemoryMovementRepository()
        references = MovementReferences(
            source_ledger=self.ledger,
            category_lookup=FakeCategoryLookup(),
            pocket_lookup=FakePocketLookup({"mes": "nequi", "propinas": "efectivo"}),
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

    async def expense(self, **overrides):
        return await self.create.execute(create_input(USER, **overrides))


# -- creating ------------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_an_expense_can_come_out_of_a_pocket_of_its_account() -> None:
    stack = Stack()

    movement = await stack.expense(pocket_id="mes", amount=40_000, source_id="nequi")

    assert movement.pocket_id == "mes"
    # The account moves exactly like any expense: the pocket is bookkeeping on top.
    assert stack.ledger.accounts["nequi"] == 960_000


@pytest.mark.asyncio
async def test_the_pocket_is_optional() -> None:
    assert (await Stack().expense()).pocket_id is None


@pytest.mark.asyncio
async def test_a_pocket_that_does_not_exist_is_refused_with_its_own_code() -> None:
    with pytest.raises(MovementPocketNotFoundError) as error:
        await Stack().expense(pocket_id="fantasma")

    assert error.value.code == "movements.pocket_not_found"
    assert error.value.http_status == 422


@pytest.mark.asyncio
async def test_a_pocket_of_another_account_is_refused() -> None:
    """Spending from "Gastos del mes" while paying with another account would drain a
    pocket of money that is sitting somewhere else."""
    with pytest.raises(MovementPocketNotFoundError):
        await Stack().expense(source_id="efectivo", pocket_id="mes")


@pytest.mark.asyncio
async def test_only_an_expense_can_name_a_pocket() -> None:
    with pytest.raises(InvalidMovementError):
        await Stack().expense(type="income", pocket_id="mes", category_id="salario")


@pytest.mark.asyncio
async def test_a_transfer_cannot_name_a_pocket() -> None:
    with pytest.raises(InvalidMovementError):
        await Stack().expense(
            type="transfer",
            category_id=None,
            destination_type="account",
            destination_id="efectivo",
            pocket_id="mes",
        )


@pytest.mark.asyncio
async def test_a_card_charge_cannot_name_a_pocket() -> None:
    with pytest.raises(InvalidMovementError):
        await Stack().expense(source_type="credit_card", source_id="visa", pocket_id="mes")


@pytest.mark.asyncio
async def test_a_blank_pocket_id_is_invalid_not_ignored() -> None:
    with pytest.raises(InvalidMovementError):
        await Stack().expense(pocket_id="  ")


# -- editing -------------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_an_expense_can_be_moved_into_a_pocket() -> None:
    stack = Stack()
    created = await stack.expense()

    updated = await stack.update.execute(
        UpdateMovementInputDTO(user_id=USER, movement_id=created.id, pocket_id="mes")
    )

    assert updated.pocket_id == "mes"
    # Same money, same account: nothing is re-settled for a pocket change.
    assert stack.ledger.applied == 1


@pytest.mark.asyncio
async def test_an_explicit_clear_takes_the_expense_out_of_its_pocket() -> None:
    stack = Stack()
    created = await stack.expense(pocket_id="mes")

    updated = await stack.update.execute(
        UpdateMovementInputDTO(user_id=USER, movement_id=created.id, clear_pocket=True)
    )

    assert updated.pocket_id is None


@pytest.mark.asyncio
async def test_an_edit_that_does_not_mention_the_pocket_keeps_it() -> None:
    stack = Stack()
    created = await stack.expense(pocket_id="mes")

    updated = await stack.update.execute(
        UpdateMovementInputDTO(user_id=USER, movement_id=created.id, description="Otro")
    )

    assert updated.pocket_id == "mes"


@pytest.mark.asyncio
async def test_changing_the_account_without_a_matching_pocket_is_refused() -> None:
    stack = Stack()
    created = await stack.expense(pocket_id="mes")

    with pytest.raises(MovementPocketNotFoundError):
        await stack.update.execute(
            UpdateMovementInputDTO(
                user_id=USER,
                movement_id=created.id,
                source_type="account",
                source_id="efectivo",
            )
        )


@pytest.mark.asyncio
async def test_changing_the_account_and_the_pocket_together_works() -> None:
    stack = Stack()
    created = await stack.expense(pocket_id="mes")

    updated = await stack.update.execute(
        UpdateMovementInputDTO(
            user_id=USER,
            movement_id=created.id,
            source_type="account",
            source_id="efectivo",
            pocket_id="propinas",
        )
    )

    assert (updated.source_id, updated.pocket_id) == ("efectivo", "propinas")


@pytest.mark.asyncio
async def test_changing_the_account_and_clearing_the_pocket_works() -> None:
    stack = Stack()
    created = await stack.expense(pocket_id="mes")

    updated = await stack.update.execute(
        UpdateMovementInputDTO(
            user_id=USER,
            movement_id=created.id,
            source_type="account",
            source_id="efectivo",
            clear_pocket=True,
        )
    )

    assert (updated.source_id, updated.pocket_id) == ("efectivo", None)


@pytest.mark.asyncio
async def test_moving_a_pocket_expense_to_a_card_needs_the_pocket_cleared() -> None:
    stack = Stack()
    created = await stack.expense(pocket_id="mes")

    with pytest.raises(InvalidMovementError):
        await stack.update.execute(
            UpdateMovementInputDTO(
                user_id=USER, movement_id=created.id, source_type="credit_card", source_id="visa"
            )
        )


@pytest.mark.asyncio
async def test_an_expense_of_a_deleted_pocket_stays_editable() -> None:
    """The stale id is history, not a new claim: fixing the description must not fail
    because the pocket was deleted months later."""
    stack = Stack()
    created = await stack.expense(pocket_id="mes")
    stack.update.references.pocket_lookup.pockets.clear()  # type: ignore[attr-defined]

    updated = await stack.update.execute(
        UpdateMovementInputDTO(user_id=USER, movement_id=created.id, description="Corregido")
    )

    assert (updated.description, updated.pocket_id) == ("Corregido", "mes")


# -- listing and aggregating ---------------------------------------------------------------


@pytest.mark.asyncio
async def test_the_listing_filters_by_pocket() -> None:
    stack = Stack()
    inside = await stack.expense(pocket_id="mes", description="Dentro")
    await stack.expense(description="Fuera")

    output = await ListMovementsUseCase(movement_repository=stack.repository).execute(
        ListMovementsInputDTO(user_id=USER, pocket_id="mes")
    )

    assert [m.id for m in output.movements] == [inside.id]


@pytest.mark.asyncio
async def test_the_spend_of_a_pocket_has_optional_bounds() -> None:
    stack = Stack()
    await stack.expense(pocket_id="mes", amount=10_000, occurred_on="2026-06-30")
    await stack.expense(pocket_id="mes", amount=20_000, occurred_on="2026-07-10")
    await stack.expense(pocket_id="propinas", source_id="efectivo", amount=5_000)
    await stack.expense(amount=99_000)  # no pocket: in nobody's balance
    use_case = GetPocketSpendUseCase(movement_repository=stack.repository)

    all_time = await use_case.execute(PocketSpendInputDTO(user_id=USER))
    july = await use_case.execute(
        PocketSpendInputDTO(user_id=USER, date_from="2026-07-01", date_to="2026-07-31")
    )
    narrowed = await use_case.execute(PocketSpendInputDTO(user_id=USER, pocket_ids=["propinas"]))

    assert {p.pocket_id: p.spent for p in all_time.pockets} == {"mes": 30_000, "propinas": 5_000}
    assert {p.pocket_id: p.spent for p in july.pockets} == {"mes": 20_000, "propinas": 5_000}
    assert [p.pocket_id for p in narrowed.pockets] == ["propinas"]


@pytest.mark.asyncio
async def test_the_spend_of_an_account_counts_only_what_was_paid_from_it() -> None:
    stack = Stack()
    await stack.expense(source_id="nequi", amount=10_000)
    await stack.expense(source_id="nequi", pocket_id="mes", amount=15_000)
    await stack.expense(source_id="efectivo", amount=3_000)
    await stack.expense(source_type="credit_card", source_id="visa", amount=70_000)
    await stack.expense(source_id="nequi", amount=1_000, occurred_on="2026-06-01")

    output = await GetAccountSpendUseCase(movement_repository=stack.repository).execute(
        AccountSpendInputDTO(user_id=USER, date_from="2026-07-01", date_to="2026-07-31")
    )

    assert {(a.account_id, a.spent, a.count) for a in output.accounts} == {
        ("nequi", 25_000, 2),
        ("efectivo", 3_000, 1),
    }
