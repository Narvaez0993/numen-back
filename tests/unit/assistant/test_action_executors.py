"""The adapters that carry a confirmed action to the module that owns it.

They translate and nothing else, so the tests are about the translation: which use
case runs and with what. The use cases themselves are stand-ins here (their rules
have their own tests) — except loans, where an edit has to rebuild the whole loan
and is worth running for real.
"""

from types import SimpleNamespace
from typing import Any

import pytest

from src.modules.assistant.adapters.outbound.actions.account_actions import (
    AccountActions,
    CreditCardActions,
    PocketActions,
)
from src.modules.assistant.adapters.outbound.actions.budget_actions import BudgetActions
from src.modules.assistant.adapters.outbound.actions.category_actions import CategoryActions
from src.modules.assistant.adapters.outbound.actions.debt_actions import DebtActions
from src.modules.assistant.adapters.outbound.actions.goal_actions import GoalActions
from src.modules.assistant.adapters.outbound.actions.loan_actions import LoanActions
from src.modules.assistant.adapters.outbound.actions.movement_actions import MovementActions
from src.modules.assistant.adapters.outbound.actions.reminder_settings_actions import (
    ReminderSettingsActions,
)
from src.modules.assistant.adapters.outbound.actions.routing_action_executor import (
    RoutingActionExecutor,
)
from src.modules.assistant.adapters.outbound.actions.subscription_actions import (
    SubscriptionActions,
)
from src.modules.assistant.application.ports.action_executor import ActionCommand
from src.modules.assistant.domain.errors import ActionNotSupportedError
from src.modules.loans.application.use_cases.create_loan import CreateLoanUseCase
from src.modules.loans.application.use_cases.delete_loan import DeleteLoanUseCase
from src.modules.loans.application.use_cases.list_loans import ListLoansUseCase
from src.modules.loans.application.use_cases.update_loan import UpdateLoanUseCase
from src.modules.loans.domain.errors import LoanNotFoundError
from tests.unit.loans.test_loans import FakeLoanRepository

from .fakes import ACCOUNT_ID, CARD_ID, CATEGORY_ID, TODAY, USER_ID


class Spy:
    """A use case that remembers what it was asked and answers with an id."""

    def __init__(self, **answer: Any) -> None:
        self.asked: list[Any] = []
        self.answer = SimpleNamespace(**({"id": "made-1"} | answer))

    async def execute(self, input_dto: Any) -> Any:
        self.asked.append(input_dto)
        return self.answer


def command(
    entity: str, action: str, target_id: str | None = None, **payload: Any
) -> ActionCommand:
    return ActionCommand(
        user_id=USER_ID,
        tier="free",
        currency="COP",
        today=TODAY,
        entity=entity,
        action=action,
        target_id=target_id,
        payload=payload,
    )


def spies(*names: str) -> dict[str, Any]:
    return {name: Spy() for name in names}


@pytest.mark.asyncio
async def test_the_router_refuses_what_no_module_offers() -> None:
    use = spies("create_category", "update_category", "delete_category")
    executor = RoutingActionExecutor(handlers={"category": CategoryActions(**use)})

    with pytest.raises(ActionNotSupportedError):
        await executor.execute(command("spaceship", "create"))
    with pytest.raises(ActionNotSupportedError):
        await executor.execute(command("category", "explode"))
    assert await executor.execute(command("category", "create", name="Mascotas", flow="expense"))


@pytest.mark.asyncio
async def test_a_recurring_payment_with_no_amount_is_created_without_one() -> None:
    use = spies("create_subscription", "update_subscription", "delete_subscription")
    actions = SubscriptionActions(**use)

    result = await actions.run(
        command(
            "subscription",
            "create",
            name="Internet",
            frequency="monthly",
            first_charge_on="2026-08-10",
            source_id=ACCOUNT_ID,
            source_type="account",
        )
    )

    [asked] = use["create_subscription"].asked
    assert result == "made-1"
    assert asked.amount is None
    assert (asked.source_type, asked.source_id) == ("account", ACCOUNT_ID)
    assert (asked.user_id, asked.currency, asked.today) == (USER_ID, "COP", TODAY)


@pytest.mark.asyncio
async def test_a_recurring_payment_is_changed_cleared_paused_resumed_and_deleted() -> None:
    use = spies("create_subscription", "update_subscription", "delete_subscription")
    actions = SubscriptionActions(**use)

    await actions.run(command("subscription", "update", "sub-1", amount=95_000))
    await actions.run(command("subscription", "update", "sub-1", amount=None, category_id=None))
    await actions.run(command("subscription", "pause", "sub-1"))
    await actions.run(command("subscription", "resume", "sub-1"))
    assert await actions.run(command("subscription", "delete", "sub-1")) is None

    changed, cleared, paused, resumed = use["update_subscription"].asked
    assert (changed.amount, changed.clear_amount, changed.active) == (95_000, False, None)
    assert (cleared.clear_amount, cleared.clear_category) == (True, True)
    assert (paused.active, resumed.active) == (False, True)
    assert use["delete_subscription"].asked[0].subscription_id == "sub-1"


@pytest.mark.asyncio
async def test_categories_start_from_the_manual_forms_defaults() -> None:
    use = spies("create_category", "update_category", "delete_category")
    actions = CategoryActions(**use)

    await actions.run(command("category", "create", name="Mascotas", flow="expense"))
    await actions.run(command("category", "update", CATEGORY_ID, name="Mercado"))
    assert await actions.run(command("category", "delete", CATEGORY_ID)) is None

    created = use["create_category"].asked[0]
    assert (created.icon, created.color, created.flow, created.tier) == (
        "tag",
        "neutral",
        "expense",
        "free",
    )
    assert use["update_category"].asked[0].name == "Mercado"
    assert use["delete_category"].asked[0].category_id == CATEGORY_ID


@pytest.mark.asyncio
async def test_accounts_cards_and_pockets_reach_their_use_cases() -> None:
    accounts = spies("create_account", "update_account", "delete_account")
    cards = spies("create_credit_card", "update_credit_card", "delete_credit_card")
    pockets = spies("create_pocket", "update_pocket", "delete_pocket")

    await AccountActions(**accounts).run(command("account", "create", name="Banco", kind="debit"))
    await AccountActions(**accounts).run(command("account", "update", ACCOUNT_ID, balance=0))
    await AccountActions(**accounts).run(command("account", "delete", ACCOUNT_ID))
    await CreditCardActions(**cards).run(
        command("credit_card", "create", name="Master", limit=4_000_000, cutoff_day=20)
    )
    await CreditCardActions(**cards).run(command("credit_card", "update", CARD_ID, due_day=28))
    await CreditCardActions(**cards).run(command("credit_card", "delete", CARD_ID))
    await PocketActions(**pockets).run(
        command("pocket", "create", name="Viaje", account_id=ACCOUNT_ID)
    )
    await PocketActions(**pockets).run(command("pocket", "update", "p-1", move_out=50_000))
    await PocketActions(**pockets).run(command("pocket", "update", "p-1", name="Paseo"))
    await PocketActions(**pockets).run(command("pocket", "delete", "p-1"))

    assert accounts["create_account"].asked[0].balance == 0
    # Zero is a balance, not "unchanged".
    assert accounts["update_account"].asked[0].balance == 0
    assert accounts["delete_account"].asked[0].account_id == ACCOUNT_ID
    assert (
        cards["create_credit_card"].asked[0].debt,
        cards["create_credit_card"].asked[0].limit,
    ) == (
        0,
        4_000_000,
    )
    assert cards["update_credit_card"].asked[0].due_day == 28
    assert cards["delete_credit_card"].asked[0].card_id == CARD_ID
    assert pockets["create_pocket"].asked[0].account_id == ACCOUNT_ID
    # Out of the pocket is a negative move; a rename moves nothing.
    assert [asked.move for asked in pockets["update_pocket"].asked] == [-50_000, None]
    assert pockets["delete_pocket"].asked[0].pocket_id == "p-1"


@pytest.mark.asyncio
async def test_setting_a_cap_changes_the_one_there_or_creates_it() -> None:
    use = spies("create_budget", "update_budget", "delete_budget")
    actions = BudgetActions(**use)

    await actions.run(command("budget", "set", "cap-1", scope="global", target=3_500_000))
    await actions.run(
        command("budget", "set", scope="category", category_id=CATEGORY_ID, target=700_000)
    )
    assert await actions.run(command("budget", "remove", "cap-1", scope="global")) is None

    assert (use["update_budget"].asked[0].budget_id, use["update_budget"].asked[0].target) == (
        "cap-1",
        3_500_000,
    )
    created = use["create_budget"].asked[0]
    assert (created.scope, created.category_id, created.target) == (
        "category",
        CATEGORY_ID,
        700_000,
    )
    assert use["delete_budget"].asked[0].budget_id == "cap-1"


@pytest.mark.asyncio
async def test_goals_reach_their_use_cases() -> None:
    use = spies("create_goal", "update_goal", "delete_goal", "contribute", "withdraw")
    actions = GoalActions(**use)

    await actions.run(command("goal", "create", name="Moto", target=8_000_000))
    await actions.run(command("goal", "update", "g-1", target_date=None))
    await actions.run(command("goal", "archive", "g-1"))
    await actions.run(command("goal", "reopen", "g-1"))
    await actions.run(command("goal", "contribute", "g-1", amount=200_000, account_id=ACCOUNT_ID))
    await actions.run(command("goal", "withdraw", "g-1", amount=50_000, account_id=ACCOUNT_ID))
    assert await actions.run(command("goal", "delete", "g-1")) is None

    edited, archived, reopened = use["update_goal"].asked
    assert (edited.clear_target_date, edited.archived) == (True, None)
    assert (archived.archived, reopened.archived) == (True, False)
    assert use["contribute"].asked[0].amount == 200_000
    assert (use["withdraw"].asked[0].goal_id, use["withdraw"].asked[0].account_id) == (
        "g-1",
        ACCOUNT_ID,
    )


@pytest.mark.asyncio
async def test_movements_debts_and_reminders_reach_their_use_cases() -> None:
    movements = spies("update_movement", "delete_movement")
    debts = spies("update_debt", "delete_debt", "write_off_debt", "reopen_debt")
    settings = {
        "get_settings": Spy(enabled=False, hour=8, default_remind="day_before"),
        "update_settings": Spy(),
    }

    await MovementActions(**movements).run(
        command(
            "movement", "update", "m-1", amount=28_000, source_id=CARD_ID, source_type="credit_card"
        )
    )
    await MovementActions(**movements).run(command("movement", "delete", "m-1"))
    await DebtActions(**debts).run(command("debt", "update", "d-1", due_on=None, amount=60_000))
    for action in ("delete", "write_off", "reopen"):
        await DebtActions(**debts).run(command("debt", action, "d-1"))
    result = await ReminderSettingsActions(**settings).run(
        command("reminder_settings", "update", enabled=True)
    )

    fixed = movements["update_movement"].asked[0]
    assert (fixed.amount, fixed.source_type, fixed.source_id) == (28_000, "credit_card", CARD_ID)
    assert movements["delete_movement"].asked[0].movement_id == "m-1"
    assert (
        debts["update_debt"].asked[0].clear_due_on,
        debts["update_debt"].asked[0].clear_note,
    ) == (
        True,
        False,
    )
    assert all(len(debts[name].asked) == 1 for name in debts)
    # The module saves the settings whole: what was not said keeps today's value.
    saved = settings["update_settings"].asked[0]
    assert (saved.enabled, saved.hour, saved.default_remind) == (True, 8, "day_before")
    assert result is None


# --- loans, for real --------------------------------------------------------------


def loans(repo: FakeLoanRepository) -> LoanActions:
    return LoanActions(
        list_loans=ListLoansUseCase(loan_repository=repo),
        create_loan=CreateLoanUseCase(loan_repository=repo),
        update_loan=UpdateLoanUseCase(loan_repository=repo),
        delete_loan=DeleteLoanUseCase(loan_repository=repo),
    )


async def a_loan(actions: LoanActions) -> str:
    loan_id = await actions.run(
        command(
            "loan",
            "create",
            name="Carro",
            balance=40_000_000,
            rate_ea=0.185,
            payment=1_200_000,
            pay_day=15,
        )
    )
    assert loan_id is not None
    return loan_id


@pytest.mark.asyncio
async def test_a_loan_starts_today_as_a_fixed_rate_one() -> None:
    repo = FakeLoanRepository()

    await a_loan(loans(repo))

    [loan] = repo.loans
    assert (loan.kind, loan.as_of, loan.balance, loan.rate_ea) == (
        "fixed",
        TODAY,
        40_000_000,
        0.185,
    )
    assert loan.remind == "day_before"


@pytest.mark.asyncio
async def test_editing_a_loan_keeps_everything_that_was_not_said() -> None:
    repo = FakeLoanRepository()
    actions = loans(repo)
    loan_id = await a_loan(actions)

    await actions.run(
        command("loan", "update", loan_id, extra_monthly=200_000, remind="week_before")
    )

    [loan] = repo.loans
    assert (loan.extra_monthly, loan.remind) == (200_000, "week_before")
    assert (loan.name, loan.balance, loan.payment, loan.pay_day) == (
        "Carro",
        40_000_000,
        1_200_000,
        15,
    )


@pytest.mark.asyncio
async def test_the_banks_figure_restarts_the_plan_today() -> None:
    repo = FakeLoanRepository()
    actions = loans(repo)
    loan_id = await a_loan(actions)

    await actions.run(command("loan", "adjust_balance", loan_id, balance=38_500_000))

    [loan] = repo.loans
    assert (loan.balance, loan.as_of, loan.adjusted_on) == (38_500_000, TODAY, TODAY)
    assert loan.payment == 1_200_000


@pytest.mark.asyncio
async def test_deleting_a_loan_and_missing_ones() -> None:
    repo = FakeLoanRepository()
    actions = loans(repo)
    loan_id = await a_loan(actions)

    with pytest.raises(LoanNotFoundError):
        await actions.run(command("loan", "update", "nope", name="X"))
    assert await actions.run(command("loan", "delete", loan_id)) is None
    assert repo.loans == []
