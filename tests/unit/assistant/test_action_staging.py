"""Everything the app lets a person do, asked for in a sentence.

Each `manage_*` tool turns what the model understood into ONE kind of draft: what
will change, shown as rows, waiting for a yes. These tests are about the three
promises that make that safe: nothing is guessed (what was not said is left for the
card to ask), only real things are touched (ids come from the user's data), and
nothing is saved here.
"""

import json
from typing import Any

import pytest

from src.modules.assistant.application.ports.accounts_reader import (
    AccountsView,
    AccountView,
    CreditCardView,
    PocketView,
)
from src.modules.assistant.application.ports.agent_model import ToolCall
from src.modules.assistant.application.ports.budgets_reader import (
    BudgetsView,
    CapView,
    CategoryCapView,
)
from src.modules.assistant.application.ports.debts_reader import DebtView
from src.modules.assistant.application.ports.goals_reader import GoalView
from src.modules.assistant.application.ports.loans_reader import LoanView
from src.modules.assistant.application.ports.movements_reader import MovementRowView
from src.modules.assistant.application.ports.reminder_settings_reader import (
    ReminderSettingsView,
)
from src.modules.assistant.application.ports.subscriptions_reader import (
    SubscriptionsView,
    SubscriptionView,
)
from src.modules.assistant.application.services.tool_registry import ToolContext, ToolOutcome
from src.modules.assistant.domain.entities.action_draft import ActionDraft

from .fakes import (
    ACCOUNT_ID,
    CARD_ID,
    CATEGORY_ID,
    CURRENCY,
    TODAY,
    USER_ID,
    FakeDebtsReader,
    FakeLoansReader,
    FakeMovementsReader,
    FakeReminderSettingsReader,
    FakeSoleSourceReader,
    registry,
)

POCKET_ID = "pocket-viaje"

WITH_POCKET = AccountsView(
    currency=CURRENCY,
    net_balance=8_000_000,
    debit_total=7_500_000,
    cash_total=500_000,
    card_debt_total=1_200_000,
    accounts=(
        AccountView(
            id=ACCOUNT_ID,
            name="Nequi",
            kind="debit",
            balance=7_500_000,
            free=7_000_000,
            pockets=(PocketView(id=POCKET_ID, name="Viaje", balance=500_000),),
        ),
        AccountView(id="acc-cash", name="Efectivo", kind="cash", balance=500_000, free=500_000),
    ),
    credit_cards=(
        CreditCardView(
            id=CARD_ID, name="Visa", debt=1_200_000, limit=5_000_000, cutoff_day=15, due_day=30
        ),
    ),
)


class Accounts:
    async def overview(self, user_id: Any, currency: str) -> AccountsView:
        return WITH_POCKET


class Subscriptions:
    def __init__(self, *, active: bool = True, amount: int | None = 89_900) -> None:
        self.view = SubscriptionView(
            id="sub-internet",
            name="Internet",
            amount=amount,
            frequency="monthly",
            next_charge_on="2026-08-10" if active else None,
            first_charge_on="2026-01-10",
            source_type="account",
            source_id=ACCOUNT_ID,
            active=active,
        )

    async def subscriptions(self, user_id: Any, currency: str, today: str) -> SubscriptionsView:
        return SubscriptionsView(monthly_total=0, yearly_total=0, subscriptions=(self.view,))

    async def upcoming_charges(self, *args: Any) -> tuple[Any, ...]:
        return ()


class Goals:
    def __init__(self, archived: bool = False) -> None:
        self.archived = archived

    async def snapshot(self, user_id: Any, currency: str, today: str) -> tuple[GoalView, ...]:
        return (
            GoalView(
                id="goal-moto",
                name="Moto",
                target=8_000_000,
                saved=1_000_000,
                pct=0.125,
                achieved=False,
                archived=self.archived,
                target_date=None,
                projected_on=None,
                needed_per_month=None,
            ),
        )


class Budgets:
    async def snapshot(self, user_id: Any, currency: str, today: str) -> BudgetsView:
        return BudgetsView(
            period=today[:7],
            days_left=4,
            month=CapView(
                id="cap-month",
                target=3_000_000,
                spent=1_000_000,
                remaining=2_000_000,
                per_day=None,
                projected=None,
                over=None,
                used=0.33,
            ),
            categories=(
                CategoryCapView(
                    id="cap-comida",
                    category_id=CATEGORY_ID,
                    target=600_000,
                    spent=0,
                    remaining=600_000,
                    over=None,
                    used=0,
                ),
            ),
        )


class Movements(FakeMovementsReader):
    async def list(
        self, user_id: Any, date_from: str, date_to: str, type: str | None = None
    ) -> tuple[MovementRowView, ...]:
        rows = (
            MovementRowView(
                id="mov-1",
                type="expense",
                amount=25_000,
                description="Almuerzo",
                category_id=CATEGORY_ID,
                occurred_on="2026-07-27",
                subscription_id=None,
                source_type="account",
                source_id=ACCOUNT_ID,
                pocket_id=None,
                counts_in=None,
            ),
            MovementRowView(
                id="mov-2",
                type="expense",
                amount=12_000,
                description="Taxi",
                category_id=None,
                occurred_on="2026-07-27",
                subscription_id=None,
                source_type="account",
                source_id=ACCOUNT_ID,
                pocket_id=None,
                counts_in=None,
            ),
        )
        return tuple(r for r in rows if date_from <= r.occurred_on <= date_to)


def loan(kind: str = "fixed") -> LoanView:
    return LoanView(
        id="loan-casa",
        name="Vivienda",
        bank="BBVA",
        kind=kind,
        balance=142_000_000,
        as_of="2026-07-01",
        payment=1_600_000,
        insurance=86_000,
        monthly_payment=1_686_000,
        extra_monthly=0,
        pay_day=5,
        rate_ea=0.112,
        inflation_ea=0,
        remind="day_before",
    )


DEBT = DebtView(
    id="debt-1",
    direction="owed_to_me",
    counterparty="Andrés",
    amount=50_000,
    paid_total=0,
    remaining=50_000,
    status="open",
    due_on=None,
)


def ctx(**over: Any) -> ToolContext:
    base: dict[str, Any] = {
        "user_id": USER_ID,
        "currency": CURRENCY,
        "today": TODAY,
        "registrations_used": 0,
        "registrations_limit": 60,
        "staged_count": 0,
    }
    base.update(over)
    return ToolContext(**base)


def full_registry(**over: Any) -> Any:
    readers: dict[str, Any] = {
        "subscriptions": Subscriptions(),
        "goals": Goals(),
        "budgets": Budgets(),
        "movements": Movements(),
        "loans": FakeLoansReader((loan(),)),
    }
    readers.update(over)
    return registry(
        accounts=readers.pop("accounts", None) or Accounts(),
        debts=FakeDebtsReader(debts=(DEBT,)),
        **readers,
    )


async def run(tool: str, reg: Any = None, **arguments: Any) -> ToolOutcome:
    return await (reg or full_registry()).execute(
        ToolCall(id="call-1", name=tool, arguments=arguments), ctx()
    )


async def staged(tool: str, reg: Any = None, **arguments: Any) -> ActionDraft:
    outcome = await run(tool, reg, **arguments)
    assert not outcome.is_error, outcome.content
    assert outcome.action_draft is not None
    assert json.loads(outcome.content)["action_draft_id"] == outcome.action_draft.id
    return outcome.action_draft


def rows(draft: ActionDraft) -> dict[str, tuple[Any, Any, str]]:
    return {row.field: (row.before, row.after, row.format) for row in draft.rows}


async def refused(tool: str, reg: Any = None, **arguments: Any) -> str:
    outcome = await run(tool, reg, **arguments)
    assert outcome.is_error
    assert outcome.action_draft is None
    return str(json.loads(outcome.content)["error"])


# --- recurring payments -----------------------------------------------------------


@pytest.mark.asyncio
async def test_remind_me_to_pay_the_internet_needs_no_amount_and_asks_the_card_for_the_source() -> (
    None
):
    draft = await staged(
        "manage_subscription", action="create", name="Internet", first_charge_on="2026-08-10"
    )

    assert (draft.entity, draft.action, draft.target_id) == ("subscription", "create", None)
    assert draft.title == "Internet"
    assert draft.missing == ("source_id",)
    assert draft.payload["frequency"] == "monthly"
    assert "amount" not in draft.payload
    assert rows(draft)["first_charge_on"] == (None, "2026-08-10", "date")
    assert "amount" not in rows(draft)
    assert (
        "do NOT ask"
        in json.loads(
            (
                await run(
                    "manage_subscription",
                    action="create",
                    name="Internet",
                    first_charge_on="2026-08-10",
                )
            ).content
        )["hint"]
    )


@pytest.mark.asyncio
async def test_a_recurring_payment_with_everything_said_misses_nothing() -> None:
    draft = await staged(
        "manage_subscription",
        action="create",
        name="Netflix",
        amount="30000",
        frequency="monthly",
        first_charge_on="2026-08-05",
        source_id=CARD_ID,
        category_id=CATEGORY_ID,
    )

    assert draft.missing == ()
    assert draft.payload["amount"] == 30_000
    assert draft.payload["source_type"] == "credit_card"
    assert rows(draft)["amount"] == (None, 30_000, "money")
    # A reference travels as an id and is SHOWN by its name.
    assert rows(draft)["source_id"] == (None, "Visa", "text")
    assert rows(draft)["category_id"] == (None, "Comida", "text")


@pytest.mark.asyncio
async def test_owning_a_single_source_is_not_a_choice_so_the_card_asks_nothing() -> None:
    draft = await staged(
        "manage_subscription",
        full_registry(accounts=FakeSoleSourceReader()),
        action="create",
        name="Internet",
        first_charge_on="2026-08-10",
    )

    assert draft.missing == ()
    assert draft.payload["source_id"] == ACCOUNT_ID
    assert draft.payload["source_type"] == "account"


@pytest.mark.asyncio
async def test_changing_a_recurring_payment_shows_before_and_after() -> None:
    draft = await staged(
        "manage_subscription", action="update", subscription_id="sub-internet", amount="95000"
    )

    assert draft.target_id == "sub-internet"
    assert draft.title == "Internet"
    assert rows(draft) == {"amount": (89_900, 95_000, "money")}
    assert draft.payload == {"amount": 95_000}


@pytest.mark.asyncio
@pytest.mark.parametrize("action", ["pause", "delete"])
async def test_pausing_or_deleting_shows_what_the_thing_is(action: str) -> None:
    draft = await staged("manage_subscription", action=action, subscription_id="sub-internet")

    before, after, _ = rows(draft)["amount"]
    assert before == 89_900
    assert after == (None if action == "delete" else 89_900)
    assert draft.payload == {}


@pytest.mark.asyncio
async def test_resuming_a_paused_payment_and_refusing_the_no_ops() -> None:
    paused = full_registry(subscriptions=Subscriptions(active=False))
    draft = await staged(
        "manage_subscription", paused, action="resume", subscription_id="sub-internet"
    )
    assert draft.action == "resume"

    assert "already paused" in await refused(
        "manage_subscription", paused, action="pause", subscription_id="sub-internet"
    )
    assert "already running" in await refused(
        "manage_subscription", action="resume", subscription_id="sub-internet"
    )


@pytest.mark.asyncio
async def test_an_invented_id_is_refused() -> None:
    error = await refused("manage_subscription", action="pause", subscription_id="sub-nope")
    assert "unknown subscription_id" in error

    assert "required" in await refused("manage_subscription", action="pause")


@pytest.mark.asyncio
async def test_what_is_required_and_not_said_is_asked_never_guessed() -> None:
    assert "first_charge_on" in await refused(
        "manage_subscription", action="create", name="Internet"
    )
    assert "nothing to change" in await refused(
        "manage_subscription", action="update", subscription_id="sub-internet"
    )
    assert "action must be one of" in await refused("manage_subscription", action="explode")


@pytest.mark.asyncio
async def test_an_account_that_is_not_the_users_is_refused() -> None:
    outcome = await run(
        "manage_subscription",
        action="create",
        name="Internet",
        first_charge_on="2026-08-10",
        source_id="acc-of-someone-else",
    )
    assert outcome.is_error


@pytest.mark.asyncio
async def test_the_quota_gates_actions_like_any_other_registration() -> None:
    outcome = await full_registry().execute(
        ToolCall(
            id="c",
            name="manage_category",
            arguments={"action": "create", "name": "Mascotas", "flow": "expense"},
        ),
        ctx(registrations_used=60),
    )
    assert outcome.is_error
    assert outcome.action_draft is None


# --- categories, accounts, cards, pockets -----------------------------------------


@pytest.mark.asyncio
async def test_categories_create_update_delete() -> None:
    created = await staged("manage_category", action="create", name="Mascotas", flow="expense")
    assert (created.entity, created.title) == ("category", "Mascotas")
    assert rows(created)["flow"] == (None, "expense", "choice")

    renamed = await staged(
        "manage_category", action="update", category_id=CATEGORY_ID, name="Comida y mercado"
    )
    assert renamed.title == "Comida"
    assert rows(renamed) == {"name": ("Comida", "Comida y mercado", "text")}

    deleted = await staged("manage_category", action="delete", category_id=CATEGORY_ID)
    assert rows(deleted)["name"] == ("Comida", None, "text")

    assert "flow" in await refused("manage_category", action="create", name="Mascotas")
    assert await refused("manage_category", action="create", name="X", flow="sideways")


@pytest.mark.asyncio
async def test_accounts_create_update_delete() -> None:
    created = await staged(
        "manage_account", action="create", name="Bancolombia", kind="debit", balance="1200000"
    )
    assert created.payload == {"name": "Bancolombia", "kind": "debit", "balance": 1_200_000}

    updated = await staged(
        "manage_account", action="update", account_id=ACCOUNT_ID, balance="7000000"
    )
    assert rows(updated) == {"balance": (7_500_000, 7_000_000, "money")}

    deleted = await staged("manage_account", action="delete", account_id=ACCOUNT_ID)
    assert deleted.title == "Nequi"
    assert rows(deleted)["balance"] == (7_500_000, None, "money")


@pytest.mark.asyncio
async def test_credit_cards_create_update_delete() -> None:
    created = await staged(
        "manage_credit_card", action="create", name="Master", limit="4000000", cutoff_day=20
    )
    assert created.payload == {"name": "Master", "limit": 4_000_000, "cutoff_day": 20}
    assert rows(created)["cutoff_day"] == (None, 20, "number")

    updated = await staged("manage_credit_card", action="update", card_id=CARD_ID, due_day=28)
    assert rows(updated) == {"due_day": (30, 28, "number")}

    assert (await staged("manage_credit_card", action="delete", card_id=CARD_ID)).title == "Visa"
    # The card's limit is the bank's: never invented.
    assert "limit" in await refused(
        "manage_credit_card", action="create", name="Master", cutoff_day=20
    )
    assert await refused(
        "manage_credit_card", action="create", name="M", limit="1000", cutoff_day=40
    )


@pytest.mark.asyncio
async def test_pockets_create_move_delete() -> None:
    created = await staged("manage_pocket", action="create", name="Navidad")
    # Two accounts: which one holds it is the person's call.
    assert created.missing == ("account_id",)

    moved = await staged("manage_pocket", action="update", pocket_id=POCKET_ID, move_in="100000")
    assert (moved.title, moved.subtitle) == ("Viaje", "Nequi")
    assert moved.payload == {"move_in": 100_000}

    assert (await staged("manage_pocket", action="delete", pocket_id=POCKET_ID)).action == "delete"
    assert "not both" in await refused(
        "manage_pocket", action="update", pocket_id=POCKET_ID, move_in="1000", move_out="500"
    )


# --- caps -------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_a_cap_is_named_by_what_it_caps_and_set_means_create_or_change() -> None:
    month = await staged("manage_budget", action="set", scope="global", target="3500000")
    assert month.target_id == "cap-month"
    assert rows(month) == {"target": (3_000_000, 3_500_000, "money")}

    category = await staged(
        "manage_budget", action="set", scope="category", category_id=CATEGORY_ID, target="700000"
    )
    assert (category.target_id, category.title) == ("cap-comida", "Comida")

    new = await staged(
        "manage_budget", action="set", scope="account", account_id=ACCOUNT_ID, target="900000"
    )
    assert new.target_id is None
    assert new.title == "Nequi"
    assert rows(new) == {"target": (None, 900_000, "money")}
    assert new.payload == {"scope": "account", "account_id": ACCOUNT_ID, "target": 900_000}


@pytest.mark.asyncio
async def test_removing_a_cap_needs_one_to_be_there() -> None:
    removed = await staged(
        "manage_budget", action="remove", scope="category", category_id=CATEGORY_ID
    )
    assert removed.target_id == "cap-comida"
    assert rows(removed) == {"target": (600_000, None, "money")}

    assert "no cap" in await refused(
        "manage_budget", action="remove", scope="pocket", pocket_id=POCKET_ID
    )
    assert "category_id is required" in await refused(
        "manage_budget", action="set", scope="category", target="1000"
    )


# --- goals ------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_goals_create_update_archive_delete() -> None:
    created = await staged(
        "manage_goal", action="create", name="Viaje", target="5000000", target_date="2027-06-01"
    )
    assert created.payload == {"name": "Viaje", "target": 5_000_000, "target_date": "2027-06-01"}

    updated = await staged("manage_goal", action="update", goal_id="goal-moto", target="9000000")
    assert rows(updated) == {"target": (8_000_000, 9_000_000, "money")}

    assert (await staged("manage_goal", action="archive", goal_id="goal-moto")).action == "archive"
    assert "not archived" in await refused("manage_goal", action="reopen", goal_id="goal-moto")
    archived = full_registry(goals=Goals(archived=True))
    assert (await staged("manage_goal", archived, action="reopen", goal_id="goal-moto")).title == (
        "Moto"
    )
    assert "already archived" in await refused(
        "manage_goal", archived, action="archive", goal_id="goal-moto"
    )
    assert (await staged("manage_goal", action="delete", goal_id="goal-moto")).action == "delete"


@pytest.mark.asyncio
@pytest.mark.parametrize("action", ["contribute", "withdraw"])
async def test_moving_money_to_a_goal_never_guesses_the_account(action: str) -> None:
    draft = await staged("manage_goal", action=action, goal_id="goal-moto", amount="200000")

    assert draft.missing == ("account_id",)
    assert draft.payload == {"amount": 200_000}
    assert rows(draft)["amount"] == (None, 200_000, "money")

    said = await staged(
        "manage_goal", action=action, goal_id="goal-moto", amount="200000", account_id=ACCOUNT_ID
    )
    assert said.missing == ()
    assert rows(said)["account_id"] == (None, "Nequi", "text")
    # How much is theirs to say.
    assert "amount" in await refused("manage_goal", action=action, goal_id="goal-moto")


# --- loans ------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_a_loan_is_created_from_what_the_bank_told_them() -> None:
    draft = await staged(
        "manage_loan",
        action="create",
        name="Carro",
        balance="40000000",
        rate_ea=18.5,
        payment="1200000",
        pay_day=15,
    )

    assert draft.payload["balance"] == 40_000_000
    # Spoken as a percentage, stored as the fraction the loans module keeps.
    assert draft.payload["rate_ea"] == pytest.approx(0.185)
    assert rows(draft)["rate_ea"] == (None, pytest.approx(0.185), "percent")
    assert "rate_ea" in await refused(
        "manage_loan", action="create", name="Carro", balance="1000", payment="10", pay_day=1
    )


@pytest.mark.asyncio
async def test_loans_update_adjust_delete() -> None:
    updated = await staged(
        "manage_loan", action="update", loan_id="loan-casa", extra_monthly="200000"
    )
    assert rows(updated) == {"extra_monthly": (None, 200_000, "money")}

    adjusted = await staged(
        "manage_loan", action="adjust_balance", loan_id="loan-casa", balance="140000000"
    )
    assert rows(adjusted) == {"balance": (142_000_000, 140_000_000, "money")}

    assert (await staged("manage_loan", action="delete", loan_id="loan-casa")).title == "Vivienda"


@pytest.mark.asyncio
async def test_a_uvr_balance_is_sent_to_its_screen() -> None:
    uvr = full_registry(loans=FakeLoansReader((loan("uvr"),)))
    error = await refused(
        "manage_loan", uvr, action="adjust_balance", loan_id="loan-casa", balance="140000000"
    )
    assert "/loans" in error


# --- movements, debts, reminders --------------------------------------------------


@pytest.mark.asyncio
async def test_an_existing_movement_is_corrected_or_deleted() -> None:
    fixed = await staged(
        "manage_movement",
        action="update",
        movement_id="mov-1",
        movement_date="2026-07-27",
        amount="28000",
        source_id=CARD_ID,
    )
    assert fixed.title == "Almuerzo"
    assert rows(fixed) == {
        "amount": (25_000, 28_000, "money"),
        "source_id": ("Nequi", "Visa", "text"),
    }
    assert fixed.payload == {"amount": 28_000, "source_id": CARD_ID, "source_type": "credit_card"}

    deleted = await staged(
        "manage_movement", action="delete", movement_id="mov-1", movement_date="2026-07-27"
    )
    assert rows(deleted)["amount"] == (25_000, None, "money")

    assert "unknown movement_id" in await refused(
        "manage_movement", action="delete", movement_id="mov-1", movement_date="2026-07-01"
    )
    assert "movement_date" in await refused("manage_movement", action="delete", movement_id="mov-1")


@pytest.mark.asyncio
async def test_a_debt_is_corrected_written_off_or_deleted() -> None:
    updated = await staged("manage_debt", action="update", debt_id="debt-1", due_on="2026-08-15")
    assert updated.title == "Andrés"
    assert rows(updated) == {"due_on": (None, "2026-08-15", "date")}

    for action in ("write_off", "reopen", "delete"):
        draft = await staged("manage_debt", action=action, debt_id="debt-1")
        assert draft.action == action
        assert rows(draft)["amount"][0] == 50_000


@pytest.mark.asyncio
async def test_reminder_settings_show_what_changes() -> None:
    reg = full_registry(
        reminders=FakeReminderSettingsReader(
            ReminderSettingsView(enabled=False, hour=8, default_remind="day_before")
        )
    )
    draft = await staged("manage_reminder_settings", reg, action="update", enabled=True, hour=19)

    assert (draft.entity, draft.target_id, draft.title) == ("reminder_settings", None, "")
    assert rows(draft) == {"enabled": (False, True, "bool"), "hour": (8, 19, "number")}
    assert await refused("manage_reminder_settings", action="update", hour=25)
    assert await refused("manage_reminder_settings", action="update", default_remind="yesterday")


# --- read tools -------------------------------------------------------------------


@pytest.mark.asyncio
async def test_the_loans_snapshot_is_a_read() -> None:
    outcome = await run("get_loans_snapshot")

    assert outcome.is_read
    payload = json.loads(outcome.content)
    assert payload["balance_total"] == 142_000_000
    assert payload["monthly_payment_total"] == 1_686_000
    assert payload["loans"][0]["name"] == "Vivienda"


@pytest.mark.asyncio
async def test_the_reminder_settings_are_a_read() -> None:
    outcome = await run("get_reminder_settings")

    assert outcome.is_read
    assert json.loads(outcome.content) == {
        "enabled": True,
        "hour": 8,
        "default_remind": "day_before",
    }


@pytest.mark.asyncio
async def test_searching_movements_finds_the_one_they_mean() -> None:
    outcome = await run("search_movements", text="  ALMUERZO ")

    assert outcome.is_read
    found = json.loads(outcome.content)
    assert [m["id"] for m in found] == ["mov-1"]
    assert found[0]["occurred_on"] == "2026-07-27"
    assert len(json.loads((await run("search_movements")).content)) == 2
