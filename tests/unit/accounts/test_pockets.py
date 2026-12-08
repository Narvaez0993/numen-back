"""Pockets: slices of an account that live inside the app.

What these tests pin down is that a pocket is **bookkeeping over the account's balance**:
creating, moving into, moving out of and deleting a pocket never change `Account.balance`,
what a pocket has left is derived from the expenses that name it, and `free` is what the
pockets are not holding.
"""

import pytest

from src.modules.accounts.application.dto.account_commands import DeleteAccountInputDTO
from src.modules.accounts.application.dto.accounts_overview import AccountsOverviewInputDTO
from src.modules.accounts.application.dto.pocket_commands import (
    CreatePocketInputDTO,
    DeletePocketInputDTO,
    UpdatePocketInputDTO,
)
from src.modules.accounts.application.services.account_pockets import AccountPocketsLoader
from src.modules.accounts.application.use_cases.create_pocket import CreatePocketUseCase
from src.modules.accounts.application.use_cases.delete_account import DeleteAccountUseCase
from src.modules.accounts.application.use_cases.delete_pocket import DeletePocketUseCase
from src.modules.accounts.application.use_cases.get_accounts_overview import (
    GetAccountsOverviewUseCase,
)
from src.modules.accounts.application.use_cases.update_pocket import UpdatePocketUseCase
from src.modules.accounts.domain.errors import (
    AccountNotFoundError,
    InvalidAccountError,
    PocketExceedsBalanceError,
    PocketExceedsFreeError,
    PocketNotFoundError,
)
from src.modules.accounts.domain.pocket_balance import free_money, pocket_balance, reserved

from .fakes import (
    FakePocketSpendReader,
    FixedClock,
    InMemoryAccountRepository,
    InMemoryCreditCardRepository,
    InMemoryPocketRepository,
    make_account,
    make_pocket,
    new_user_id,
)


class World:
    """One user with an account of 1.000.000, wired like the composition root does."""

    def __init__(self, *, balance: int = 1_000_000, spent: dict[str, int] | None = None) -> None:
        self.user_id = new_user_id()
        self.account = make_account(self.user_id, balance=balance)
        self.accounts = InMemoryAccountRepository(self.account)
        self.cards = InMemoryCreditCardRepository()
        self.pockets = InMemoryPocketRepository()
        self.spending = FakePocketSpendReader(spent)
        books = AccountPocketsLoader(
            account_repository=self.accounts,
            pocket_repository=self.pockets,
            spend_reader=self.spending,
        )
        self.create = CreatePocketUseCase(
            books=books, pocket_repository=self.pockets, clock=FixedClock()
        )
        self.update = UpdatePocketUseCase(books=books, pocket_repository=self.pockets)
        self.delete = DeletePocketUseCase(pocket_repository=self.pockets)
        self.overview = GetAccountsOverviewUseCase(
            account_repository=self.accounts,
            credit_card_repository=self.cards,
            pocket_repository=self.pockets,
            pocket_spend_reader=self.spending,
        )

    async def open_pocket(self, name: str = "Gastos del mes", amount: int = 0):
        return await self.create.execute(
            CreatePocketInputDTO(
                user_id=self.user_id, account_id=self.account.id, name=name, amount=amount
            )
        )

    async def account_view(self):
        output = await self.overview.execute(
            AccountsOverviewInputDTO(user_id=self.user_id, currency="COP")
        )
        return output.accounts[0]


# -- the arithmetic ----------------------------------------------------------------------


def test_a_pocket_has_what_it_was_given_minus_what_it_spent() -> None:
    assert pocket_balance(allocated=300_000, spent=120_000) == 180_000


def test_an_overspent_pocket_reports_the_negative_balance() -> None:
    assert pocket_balance(allocated=100_000, spent=130_000) == -30_000


def test_free_is_the_balance_minus_what_the_pockets_hold() -> None:
    assert free_money(account_balance=1_000_000, balances=[300_000, 150_000]) == 550_000


def test_an_overspent_pocket_holds_nothing_and_does_not_hand_money_back() -> None:
    """Account 600.000 after a pocket of 300.000 spent 400.000: the 100.000 excess already
    left the free money. Counting the -100.000 as a reserve would show 700.000 free."""
    assert reserved([-100_000, 50_000]) == 50_000
    assert free_money(account_balance=600_000, balances=[-100_000]) == 600_000


def test_free_can_be_negative_when_the_account_is_overdrawn() -> None:
    assert free_money(account_balance=-20_000, balances=[]) == -20_000


# -- creating -----------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_creating_a_pocket_puts_money_in_without_moving_the_balance() -> None:
    world = World()

    pocket = await world.open_pocket(amount=300_000)

    assert (pocket.allocated, pocket.spent, pocket.balance) == (300_000, 0, 300_000)
    assert world.account.balance == 1_000_000
    view = await world.account_view()
    assert view.balance == 1_000_000
    assert view.free == 700_000
    assert [p.name for p in view.pockets] == ["Gastos del mes"]


@pytest.mark.asyncio
async def test_a_pocket_can_take_exactly_what_is_free() -> None:
    world = World()

    pocket = await world.open_pocket(amount=1_000_000)

    assert pocket.balance == 1_000_000
    assert (await world.account_view()).free == 0


@pytest.mark.asyncio
async def test_a_pocket_cannot_take_more_than_is_free() -> None:
    world = World()
    await world.open_pocket(amount=800_000)

    with pytest.raises(PocketExceedsFreeError):
        await world.open_pocket("Ahorro", amount=200_001)

    assert len(world.pockets.pockets) == 1


@pytest.mark.asyncio
async def test_money_already_spent_by_a_pocket_does_not_come_back_as_free() -> None:
    """Given 300.000 and 100.000 spent from it, the pocket holds 200.000. The account's
    balance (900.000) already dropped by those 100.000, so free is 700.000: derived from
    the balance and the pockets, never stored."""
    world = World(balance=900_000)
    pocket = await world.open_pocket(amount=300_000)
    world.spending.spent[pocket.id] = 100_000

    view = await world.account_view()

    assert view.pockets[0].spent == 100_000
    assert view.pockets[0].balance == 200_000
    assert view.free == 700_000


@pytest.mark.asyncio
async def test_an_empty_pocket_is_always_allowed() -> None:
    """Even on an overdrawn account: it takes nothing from anyone."""
    world = World(balance=-5_000)

    pocket = await world.open_pocket(amount=0)

    assert pocket.allocated == 0


@pytest.mark.asyncio
async def test_a_pocket_needs_a_real_name_and_a_real_amount() -> None:
    world = World()

    with pytest.raises(InvalidAccountError):
        await world.open_pocket(name="   ")
    with pytest.raises(InvalidAccountError):
        await world.open_pocket(name="x" * 41)
    with pytest.raises(InvalidAccountError):
        await world.open_pocket(amount=-1)


@pytest.mark.asyncio
async def test_a_pocket_of_an_account_that_is_not_yours_is_not_found() -> None:
    world = World()

    with pytest.raises(AccountNotFoundError):
        await world.create.execute(
            CreatePocketInputDTO(user_id=new_user_id(), account_id=world.account.id, name="x")
        )


# -- «Pasar plata» -------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_moving_in_takes_from_free_and_never_from_the_balance() -> None:
    world = World()
    pocket = await world.open_pocket(amount=100_000)

    moved = await world.update.execute(
        UpdatePocketInputDTO(user_id=world.user_id, pocket_id=pocket.id, move=250_000)
    )

    assert moved.allocated == 350_000
    assert world.account.balance == 1_000_000
    assert (await world.account_view()).free == 650_000


@pytest.mark.asyncio
async def test_moving_in_more_than_is_free_is_refused() -> None:
    world = World()
    pocket = await world.open_pocket(amount=100_000)

    with pytest.raises(PocketExceedsFreeError):
        await world.update.execute(
            UpdatePocketInputDTO(user_id=world.user_id, pocket_id=pocket.id, move=900_001)
        )

    assert world.pockets.pockets[0].allocated == 100_000


@pytest.mark.asyncio
async def test_moving_out_gives_money_back_to_free() -> None:
    world = World()
    pocket = await world.open_pocket(amount=300_000)

    moved = await world.update.execute(
        UpdatePocketInputDTO(user_id=world.user_id, pocket_id=pocket.id, move=-100_000)
    )

    assert moved.allocated == 200_000
    assert (await world.account_view()).free == 800_000


@pytest.mark.asyncio
async def test_moving_out_is_bounded_by_what_the_pocket_has_left_not_what_it_was_given() -> None:
    world = World()
    pocket = await world.open_pocket(amount=300_000)
    world.spending.spent[pocket.id] = 250_000  # 50.000 left

    with pytest.raises(PocketExceedsBalanceError):
        await world.update.execute(
            UpdatePocketInputDTO(user_id=world.user_id, pocket_id=pocket.id, move=-50_001)
        )
    moved = await world.update.execute(
        UpdatePocketInputDTO(user_id=world.user_id, pocket_id=pocket.id, move=-50_000)
    )

    assert moved.balance == 0


@pytest.mark.asyncio
async def test_an_overspent_pocket_cannot_give_anything_back() -> None:
    world = World()
    pocket = await world.open_pocket(amount=100_000)
    world.spending.spent[pocket.id] = 130_000

    with pytest.raises(PocketExceedsBalanceError):
        await world.update.execute(
            UpdatePocketInputDTO(user_id=world.user_id, pocket_id=pocket.id, move=-1)
        )


@pytest.mark.asyncio
async def test_a_pocket_can_be_renamed_without_moving_money() -> None:
    world = World()
    pocket = await world.open_pocket(amount=100_000)

    renamed = await world.update.execute(
        UpdatePocketInputDTO(user_id=world.user_id, pocket_id=pocket.id, name="Mercado")
    )

    assert (renamed.name, renamed.allocated) == ("Mercado", 100_000)


@pytest.mark.asyncio
async def test_someone_elses_pocket_is_not_found() -> None:
    world = World()
    pocket = await world.open_pocket(amount=10_000)

    with pytest.raises(PocketNotFoundError):
        await world.update.execute(
            UpdatePocketInputDTO(user_id=new_user_id(), pocket_id=pocket.id, move=1)
        )


# -- deleting ------------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_deleting_a_pocket_frees_its_money_and_touches_no_balance() -> None:
    world = World()
    pocket = await world.open_pocket(amount=300_000)

    await world.delete.execute(DeletePocketInputDTO(user_id=world.user_id, pocket_id=pocket.id))

    view = await world.account_view()
    assert view.pockets == []
    assert view.free == view.balance == 1_000_000


@pytest.mark.asyncio
async def test_deleting_a_pocket_that_is_not_yours_is_not_found() -> None:
    world = World()
    pocket = await world.open_pocket()

    with pytest.raises(PocketNotFoundError):
        await world.delete.execute(DeletePocketInputDTO(user_id=new_user_id(), pocket_id=pocket.id))


@pytest.mark.asyncio
async def test_deleting_the_account_deletes_its_pockets_and_only_its_own() -> None:
    world = World()
    await world.open_pocket(amount=10_000)
    other = make_account(world.user_id, name="Efectivo", kind="cash")
    await world.accounts.save(other)
    survivor = make_pocket(world.user_id, other.id, name="Propinas")
    await world.pockets.save(survivor)

    await DeleteAccountUseCase(
        account_repository=world.accounts, pocket_repository=world.pockets
    ).execute(DeleteAccountInputDTO(user_id=world.user_id, account_id=world.account.id))

    assert world.pockets.pockets == [survivor]


# -- the overview --------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_someone_without_pockets_costs_no_aggregation() -> None:
    world = World()

    view = await world.account_view()

    assert view.pockets == []
    assert view.free == view.balance
    assert world.spending.reads == 0


@pytest.mark.asyncio
async def test_each_account_only_lists_its_own_pockets() -> None:
    world = World()
    other = make_account(world.user_id, name="Efectivo", kind="cash", balance=50_000)
    await world.accounts.save(other)
    await world.open_pocket("Gastos del mes", amount=200_000)
    await world.create.execute(
        CreatePocketInputDTO(
            user_id=world.user_id, account_id=other.id, name="Propinas", amount=20_000
        )
    )

    output = await world.overview.execute(
        AccountsOverviewInputDTO(user_id=world.user_id, currency="COP")
    )
    by_name = {a.name: a for a in output.accounts}

    assert [p.name for p in by_name["Nequi"].pockets] == ["Gastos del mes"]
    assert by_name["Nequi"].free == 800_000
    assert [p.name for p in by_name["Efectivo"].pockets] == ["Propinas"]
    assert by_name["Efectivo"].free == 30_000
    # The totals are the accounts' balances: pockets do not change what the user has.
    assert output.debit_total == 1_000_000
    assert output.cash_total == 50_000
