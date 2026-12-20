"""Tu semana v2: six adaptive stories, honest slack math, prioritized plays (the
small-purchases cap included) and last week's play brought back with its state."""

import dataclasses
from datetime import UTC, datetime
from uuid import UUID

from src.modules.assistant.application.dto.slides import WEEKLY_PAYLOAD_ADAPTER
from src.modules.assistant.application.ports.accounts_reader import (
    AccountsView,
    AccountView,
    PocketView,
)
from src.modules.assistant.application.ports.budgets_reader import (
    BudgetsView,
    CategoryCapView,
    PocketCapView,
)
from src.modules.assistant.application.ports.categories_reader import CategoryView
from src.modules.assistant.application.ports.goals_reader import GoalView
from src.modules.assistant.application.ports.movements_reader import (
    MovementRowView,
    PeriodSummaryView,
)
from src.modules.assistant.application.ports.subscriptions_reader import UpcomingChargeView
from src.modules.assistant.application.ports.users_reader import UserView
from src.modules.assistant.application.services.corte_composer import PlayDraft
from src.modules.assistant.application.services.weekly_composer import (
    WeeklyFacts,
    compose_weekly,
    pick_weekly_plays,
)
from src.modules.assistant.application.use_cases.compose_weekly_review import (
    ComposeWeeklyReviewUseCase,
)
from src.modules.assistant.application.use_cases.run_weekly_reviews import (
    RunWeeklyReviewsUseCase,
)
from src.modules.assistant.domain.entities.agent_output import WEEKLY_REVIEW
from src.modules.assistant.domain.slack import monthly_slack
from tests.unit.assistant.fakes import (
    USER_ID,
    FakeAgentOutputRepository,
    agent_output,
    play,
)
from tests.unit.assistant.story_builders import (
    CATEGORIES,
    NAMES,
    RowsMovementsReader,
    days_of,
    row,
    summary_of,
)

PERIOD = "2026-W31"  # Jul 27 - Aug 2; reviewed on Monday Aug 3
TODAY = "2026-08-03"
NOW = datetime(2026, 8, 3, 7, 0, 0, tzinfo=UTC)


class FixedClock:
    def now(self) -> datetime:
        return NOW


def week_rows() -> list[MovementRowView]:
    return [
        row("2026-07-27", 52_000, "Rappi", "domi"),
        row("2026-07-28", 4_000, "Tinto", "cafe"),
        row("2026-07-29", 268_000, "Éxito Laureles", "mercado"),
        row("2026-07-29", 4_500, "Tinto", "cafe"),
        row("2026-07-29", 8_200, "Panadería", "cafe"),
        row("2026-08-01", 112_000, "Bar", None),
        row("2026-08-02", 48_000, "Rappi", "domi"),
    ]


def history_rows() -> list[MovementRowView]:
    """The eight weeks before: four big market runs and twelve tintos (enough for a
    small-purchase threshold), spread over five weeks."""
    rows = [row(day, 400_000, "Mercado", "mercado") for day in ("2026-06-03", "2026-06-10")]
    rows += [row(day, 400_000, "Mercado", "mercado") for day in ("2026-07-08", "2026-07-15")]
    rows += [row(f"2026-07-{d:02d}", 5_000, "Tinto", "cafe") for d in range(1, 13)]
    return rows


def window() -> tuple[MovementRowView, ...]:
    return (*history_rows(), *week_rows())


def span(date_from: str, date_to: str, **overrides: object) -> PeriodSummaryView:
    base: dict[str, object] = {
        "date_from": date_from,
        "date_to": date_to,
        "expense_total": 200_000,
        "income_total": 4_000_000,
        "count": 3,
        "by_category": (),
    }
    base.update(overrides)
    return PeriodSummaryView(**base)  # type: ignore[arg-type]


def cap(cid: str, target: int, spent: int, *, bid: str = "b-1", **extra: object) -> CategoryCapView:
    over = spent - target if spent > target else None
    return CategoryCapView(
        id=bid,
        category_id=cid,
        target=target,
        spent=spent,
        remaining=target - spent,
        over=over,
        used=spent / target,
        **extra,  # type: ignore[arg-type]
    )


def budgets(*categories: CategoryCapView, pockets: tuple = ()) -> BudgetsView:
    return BudgetsView(
        period="2026-08", days_left=29, month=None, categories=categories, pockets=pockets
    )


def goal(needed: int | None = 400_000, pct: float = 0.6) -> GoalView:
    return GoalView(
        id="g-1",
        name="Viaje",
        target=5_000_000,
        saved=int(5_000_000 * pct),
        pct=pct,
        achieved=False,
        archived=False,
        target_date="2026-12-31",
        projected_on=None,
        needed_per_month=needed,
    )


def accounts(free: int = 1_200_000) -> AccountsView:
    return AccountsView(
        currency="COP",
        net_balance=free,
        debit_total=free,
        cash_total=0,
        card_debt_total=0,
        accounts=(
            AccountView(
                id="acc-nequi",
                name="Nequi",
                kind="debit",
                balance=free + 100_000,
                free=free,
                pockets=(PocketView(id="pk-salidas", name="Salidas", balance=100_000),),
            ),
        ),
        credit_cards=(),
    )


def charge(name: str, amount: int, due_on: str) -> UpcomingChargeView:
    return UpcomingChargeView(
        subscription_id=f"s-{name}",
        subscription_name=name,
        amount=amount,
        due_on=due_on,
        status="scheduled",
        charge_id=None,
    )


def facts(**overrides: object) -> WeeklyFacts:
    rows = week_rows()
    base: dict[str, object] = {
        "period": PERIOD,
        "currency": "COP",
        "today": TODAY,
        "week": summary_of(rows, "2026-07-27", "2026-08-02"),
        "week_rows": tuple(rows),
        "window": window(),
        "history_days": days_of(history_rows()),
        "month_to_date": span("2026-08-01", TODAY),
        "month_rows": (row("2026-08-01", 112_000, "Bar", None),),
        "charges": (charge("Netflix", 44_900, "2026-08-08"), charge("Gym", 110_000, "2026-08-20")),
        "until": "2026-08-31",
        "accounts": accounts(),
        "categories": CATEGORIES,
        "category_names": NAMES,
        "budgets": budgets(),
        "goals": (goal(),),
        "treat_slack_fraction": 0.10,
        "previous_plays": (),
        "tier": "free",
        "category_caps_free_limit": 2,
        "user_key": str(USER_ID),
    }
    base.update(overrides)
    return WeeklyFacts(**base)  # type: ignore[arg-type]


def slides_of(f: WeeklyFacts, plays: list[tuple[str, PlayDraft]] | None = None) -> dict[str, dict]:
    composed = compose_weekly(f, plays or [])
    WEEKLY_PAYLOAD_ADAPTER.validate_python({"version": 2, "slides": composed.slides})
    return {s["type"]: s for s in composed.slides}


# --- slack: the domain's "does it fit" ---


def test_slack_subtracts_everything_and_can_go_negative() -> None:
    assert monthly_slack(4_000_000, 1_500_000, 300_000, 400_000) == 1_800_000
    assert monthly_slack(0, 100_000, 0, None) == -100_000


# --- the stories ---


def test_a_full_week_plays_six_stories_in_order() -> None:
    full = facts(budgets=budgets(cap("domi", 300_000, 100_000)))
    plays = [("p-1", PlayDraft(action="treat", params={"amount": 50_000}))]
    previous = (play(status="applied"),)
    composed = compose_weekly(dataclasses.replace(full, previous_plays=previous), plays)
    assert [s["type"] for s in composed.slides] == [
        "week_cover",
        "week_days",
        "week_categories",
        "week_caps",
        "upcoming",
        "week_play",
    ]
    WEEKLY_PAYLOAD_ADAPTER.validate_python({"version": 2, "slides": composed.slides})


def test_the_cover_compares_with_a_normal_week() -> None:
    cover = slides_of(facts())["week_cover"]
    # Weeks with spending: 400.000, 400.000, 25.000, 435.000 and 400.000 → 332.000.
    assert (cover["total"], cover["normal"]) == (496_700, 332_000)
    assert cover["delta_pct"] == 0.4961
    assert "50" in cover["text"]

    first = slides_of(facts(history_days=()))["week_cover"]
    assert (first["normal"], first["delta_pct"]) == (None, None)


def test_the_top_day_is_named_with_its_loose_big_expense() -> None:
    days = slides_of(facts())["week_days"]
    assert days["by_day"] == [52_000, 4_000, 280_700, 0, 0, 112_000, 48_000]
    assert (days["top_day"], days["top_pct"]) == (2, 0.5651)
    assert days["top_movement"] == {"label": "Éxito Laureles", "amount": 268_000, "more": 2}
    assert days["without_top"] == 228_700
    assert "Éxito Laureles" in days["text"]


def test_categories_keep_the_unclassified_and_count_small_purchases() -> None:
    story = slides_of(facts())["week_categories"]
    assert [(i["category_id"], i["name"], i["amount"]) for i in story["items"]] == [
        ("mercado", "Mercado", 268_000),
        (None, "Sin categoría", 112_000),
        ("domi", "Domicilios", 100_000),
    ]
    assert story["items"][1]["icon"] is None
    assert story["items"][0]["icon"] == "shopping-cart"
    assert story["items"][0]["pct"] == round(268_000 / 496_700, 4)
    # Threshold over 90 days = 10.000 (floor): the two tintos and the panadería.
    assert (story["small_count"], story["small_total"]) == (3, 16_700)


def test_caps_are_paced_unless_one_expense_made_the_month() -> None:
    caps = facts(
        budgets=budgets(
            cap("mercado", 900_000, 279_200, per_day=21_000, runs_out_on="2026-08-09"),
            cap("domi", 300_000, 100_000, per_day=7_000, runs_out_on="2026-08-19"),
            pockets=(
                PocketCapView(
                    id="b-p",
                    pocket_id="pk-salidas",
                    account_id="acc-nequi",
                    target=100_000,
                    spent=130_000,
                    remaining=-30_000,
                    over=None,
                    used=1.3,
                ),
            ),
        ),
        month_rows=(
            row("2026-08-01", 268_000, "Éxito", "mercado"),
            row("2026-08-02", 11_200, "Tienda", "mercado"),
            row("2026-08-01", 50_000, "Rappi", "domi"),
            row("2026-08-02", 50_000, "Rappi", "domi"),
        ),
    )
    story = slides_of(caps)["week_caps"]
    by_name = {i["name"]: i for i in story["items"]}
    assert by_name["Mercado"]["one_off"] is True  # 268.000 is 96 % of its month
    assert (by_name["Mercado"]["runs_out_on"], by_name["Mercado"]["per_day"]) == (None, None)
    assert by_name["Domicilios"]["one_off"] is False
    assert by_name["Domicilios"]["runs_out_on"] == "2026-08-19"
    assert by_name["Salidas"]["scope"] == "pocket"
    # Most urgent first: the one already over, then the one that runs out.
    assert [i["name"] for i in story["items"]] == ["Salidas", "Domicilios", "Mercado"]
    assert "Salidas" in story["text"]


def test_no_caps_no_caps_story() -> None:
    assert "week_caps" not in slides_of(facts())


def test_upcoming_spreads_whats_free_until_the_month_ends() -> None:
    story = slides_of(facts())["upcoming"]
    # Charges in the next 7 days only; per day counts every charge until the horizon:
    # (1.200.000 - 44.900 - 110.000) / 29 days (Aug 3 - Aug 31).
    assert story["items"] == [{"name": "Netflix", "amount": 44_900, "due_on": "2026-08-08"}]
    assert (story["free_balance"], story["until"]) == (1_200_000, "2026-08-31")
    # (1.200.000 - 44.900 - 110.000) / 29 = 36.037, said as $36.000: rounded down, never up.
    assert story["per_day"] == 36_000
    assert "31 de agosto" in story["text"]


def test_upcoming_lasts_until_next_month_when_the_salary_came_early() -> None:
    story = slides_of(facts(until="2026-09-30"))["upcoming"]
    assert story["until"] == "2026-09-30"
    assert story["per_day"] == 17_000  # (1.200.000 - 154.900) / 59 = 17.713, rounded down


def test_upcoming_without_accounts_does_not_play_and_tight_money_says_so() -> None:
    no_accounts = AccountsView(
        currency="COP",
        net_balance=0,
        debit_total=0,
        cash_total=0,
        card_debt_total=0,
        accounts=(),
        credit_cards=(),
    )
    assert "upcoming" not in slides_of(facts(accounts=no_accounts))
    tight = slides_of(facts(accounts=accounts(free=100_000)))["upcoming"]
    assert tight["per_day"] == 0


def test_last_weeks_play_comes_back_with_its_current_state() -> None:
    applied = play(status="applied", text="Techo para Comida")
    story = slides_of(
        facts(previous_plays=(play(id="p-0", status="proposed"), applied)),
        [("p-new", PlayDraft(action="treat", params={"amount": 50_000}))],
    )["week_play"]
    assert story["previous"] == {"text": "Techo para Comida", "status": "applied"}
    assert story["play_id"] == "p-new"

    nothing = slides_of(facts())
    assert "week_play" not in nothing


# --- the plays, by priority ---


def test_broken_cap_beats_everything_and_kills_the_treat() -> None:
    troubled = facts(budgets=budgets(cap("comida", 300_000, 470_000, bid="b-c")), goals=())
    plays = pick_weekly_plays(troubled)
    assert [p.action for p in plays] == ["raise_category_cap"]
    assert plays[0].params["target"] == 470_000  # round_to_nice of spent


def test_a_blown_cap_without_a_projection_still_counts_as_broken() -> None:
    # `over` is budgets' projection (null early in the month); `used` is the fact.
    blown = CategoryCapView(
        id="b-c",
        category_id="comida",
        target=300_000,
        spent=420_000,
        remaining=-120_000,
        over=None,
        used=1.4,
    )
    plays = pick_weekly_plays(facts(budgets=budgets(blown), goals=()))
    assert [p.action for p in plays] == ["raise_category_cap"]
    assert plays[0].params["target"] == 420_000  # the real spend, not target x 1.25


def test_a_cap_past_80_percent_gets_headroom() -> None:
    plays = pick_weekly_plays(facts(budgets=budgets(cap("comida", 400_000, 340_000)), goals=()))
    assert plays[0].action == "raise_category_cap"
    assert plays[0].params["target"] == 500_000  # 400k x 1.25


def test_no_cap_to_fix_caps_what_repeats_most_in_the_small_purchases() -> None:
    plays = pick_weekly_plays(facts(goals=()))
    assert [p.action for p in plays] == ["set_category_cap"]  # and no treat beside it
    small_cap = plays[0]
    assert small_cap.params["category_id"] == "cafe"
    # Café's last 30 days (Jul 4 - Aug 2): nine tintos (45.000) plus the week's 16.700,
    # so 0.9 x 61.700 = 55.530, rounded down to 55.000.
    assert small_cap.params["target"] == 55_000
    assert small_cap.reason == "small"


def test_the_small_purchases_cap_respects_the_free_plan_and_existing_caps() -> None:
    full = facts(budgets=budgets(cap("a", 900_000, 1), cap("b", 900_000, 1)), goals=())
    assert all(p.action != "set_category_cap" for p in pick_weekly_plays(full))
    capped = facts(budgets=budgets(cap("cafe", 900_000, 1)), goals=())
    assert all(p.action != "set_category_cap" for p in pick_weekly_plays(capped))


def test_goal_contribution_fits_inside_the_slack() -> None:
    tight = facts(
        month_to_date=span("2026-08-01", TODAY, expense_total=3_500_000),
        charges=(charge("Gym", 200_000, "2026-08-20"),),
    )
    contribute = next(p for p in pick_weekly_plays(tight) if p.action == "contribute_goal")
    # slack = 4M - 3.5M - 200k = 300k < needed 400k → capped by the slack.
    assert contribute.params["amount"] == 300_000


def test_treat_needs_a_clean_week_and_real_slack() -> None:
    clean = facts(window=tuple(week_rows()))  # no small-purchase threshold: no cap play
    treat = next(p for p in pick_weekly_plays(clean) if p.action == "treat")
    # slack after goal = 4M - 200k - 154.9k - 400k = 3.245.100; treat = 20 % rounded down.
    assert treat.params["amount"] == 640_000

    no_income = facts(
        window=tuple(week_rows()), month_to_date=span("2026-08-01", TODAY, income_total=0)
    )
    assert all(p.action != "treat" for p in pick_weekly_plays(no_income))


def test_charges_after_this_month_do_not_eat_this_months_slack() -> None:
    later = facts(charges=(charge("Seguro", 3_000_000, "2026-09-05"),), until="2026-09-30")
    assert later.pending_charges == 0


# --- the compose use case ---


def user(uid: UUID = USER_ID, tier: str = "free") -> UserView:
    return UserView(
        user_id=uid,
        tier=tier,
        language="es",
        currency="COP",
        objective=None,
        timezone="America/Bogota",
    )


class StubBudgetsReader:
    async def snapshot(self, user_id: UUID, currency: str, today: str) -> BudgetsView:
        return budgets()


class StubGoalsReader:
    async def snapshot(self, user_id: UUID, currency: str, today: str) -> tuple[GoalView, ...]:
        return (goal(),)


class StubCategoriesReader:
    async def all(self, user_id: UUID) -> tuple[CategoryView, ...]:
        return CATEGORIES


class StubSubscriptionsReader:
    def __init__(self) -> None:
        self.asked: list[tuple[str, str]] = []

    async def upcoming_charges(
        self, user_id: UUID, currency: str, date_from: str, date_to: str, limit: int = 10
    ) -> tuple[UpcomingChargeView, ...]:
        self.asked.append((date_from, date_to))
        return (charge("Netflix", 44_900, "2026-08-08"),)


class StubAccountsReader:
    async def overview(self, user_id: UUID, currency: str) -> AccountsView:
        return accounts()


def build_compose(
    outputs: FakeAgentOutputRepository,
    movements: RowsMovementsReader,
    subscriptions: StubSubscriptionsReader | None = None,
) -> ComposeWeeklyReviewUseCase:
    return ComposeWeeklyReviewUseCase(
        outputs=outputs,
        movements_reader=movements,  # type: ignore[arg-type]
        budgets_reader=StubBudgetsReader(),
        goals_reader=StubGoalsReader(),
        categories_reader=StubCategoriesReader(),
        subscriptions_reader=subscriptions or StubSubscriptionsReader(),  # type: ignore[arg-type]
        accounts_reader=StubAccountsReader(),
        clock=FixedClock(),
        treat_slack_fraction=0.10,
        category_caps_free_limit=2,
    )


def test_the_use_case_has_no_model_and_no_action_log() -> None:
    fields = {f.name for f in dataclasses.fields(ComposeWeeklyReviewUseCase)}
    assert not fields & {"agent_model", "action_log", "pricing", "model_name"}


async def test_weekly_review_lands_as_v2_stories_with_plays_and_accountability() -> None:
    outputs = FakeAgentOutputRepository()
    previous = agent_output(
        kind=WEEKLY_REVIEW,
        period="2026-W30",
        payload={"version": 2, "slides": []},
        plays=(play(status="applied"),),
    )
    await outputs.add(previous)
    rows = [
        *history_rows(),
        *week_rows(),
        row("2026-08-03", 3_500_000, "Salario", "salario", type="income", counts_in="2026-09"),
    ]
    movements = RowsMovementsReader(rows, income_by_month={"2026-08": 4_000_000})
    subscriptions = StubSubscriptionsReader()
    use_case = build_compose(outputs, movements, subscriptions)

    output_id = await use_case.execute(user(), PERIOD)

    assert output_id is not None
    stored = outputs.outputs[output_id]
    assert stored.kind == WEEKLY_REVIEW
    assert stored.payload["version"] == 2
    WEEKLY_PAYLOAD_ADAPTER.validate_python(stored.payload)
    slides = {s["type"]: s for s in stored.payload["slides"]}
    assert slides["week_cover"]["total"] == 496_700
    assert slides["week_play"]["previous"] == {"text": play().text, "status": "applied"}
    assert slides["week_play"]["play_id"] == stored.plays[0].id
    assert [p.action for p in stored.plays] == ["set_category_cap", "contribute_goal"]
    assert all(p.text for p in stored.plays)
    # An income of August marked for September: the money must last until Sep 30.
    assert slides["upcoming"]["until"] == "2026-09-30"
    assert subscriptions.asked == [(TODAY, "2026-09-30")]
    # The 90-day window is read month by month, ending on the week's Sunday.
    assert movements.list_calls[:4] == [
        ("2026-05-05", "2026-05-31", "expense"),
        ("2026-06-01", "2026-06-30", "expense"),
        ("2026-07-01", "2026-07-31", "expense"),
        ("2026-08-01", "2026-08-02", "expense"),
    ]


async def test_thin_weeks_skip() -> None:
    outputs = FakeAgentOutputRepository()
    thin = RowsMovementsReader([row("2026-07-28", 1_000), row("2026-07-29", 1_000)])
    use_case = build_compose(outputs, thin)

    assert await use_case.execute(user(), PERIOD) is None
    assert outputs.outputs == {}
    assert thin.list_calls == []


# --- the sweep and its audience ---


class FakeUsersReader:
    def __init__(self, *users: UserView) -> None:
        self.users = users
        self.asked_tier: list[str | None] = []

    async def list_users(self, tier: str | None = None) -> tuple[UserView, ...]:
        self.asked_tier.append(tier)
        return tuple(u for u in self.users if tier is None or u.tier == tier)


class ScriptedCompose:
    def __init__(self) -> None:
        self.seen: list[UUID] = []

    async def execute(self, target: UserView, period: str) -> str | None:
        self.seen.append(target.user_id)
        return "out-1"


async def test_audience_all_sweeps_everyone_and_plus_filters() -> None:
    free = user(UUID("00000000-0000-0000-0000-000000000001"), tier="free")
    plus = user(UUID("00000000-0000-0000-0000-000000000002"), tier="plus")
    reader = FakeUsersReader(free, plus)

    compose = ScriptedCompose()
    everyone = RunWeeklyReviewsUseCase(
        users_reader=reader,
        compose=compose,  # type: ignore[arg-type]
        clock=FixedClock(),
        audience="all",
    )
    counts = await everyone.execute()
    assert counts == {"generated": 2, "skipped": 0, "failed": 0}
    assert reader.asked_tier == [None]

    compose_plus = ScriptedCompose()
    plus_only = RunWeeklyReviewsUseCase(
        users_reader=reader,
        compose=compose_plus,  # type: ignore[arg-type]
        clock=FixedClock(),
        audience="plus",
    )
    await plus_only.execute()
    assert compose_plus.seen == [plus.user_id]
