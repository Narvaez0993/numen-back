"""El Corte v2: ten adaptive stories, every sentence a template, the deterministic
play, the use case that never touches a model, and the cross-tenant sweep."""

import dataclasses
from datetime import UTC, datetime
from uuid import UUID

from src.modules.assistant.application.dto.slides import MONTHLY_PAYLOAD_ADAPTER
from src.modules.assistant.application.ports.accounts_reader import (
    AccountsView,
    AccountView,
    PocketView,
)
from src.modules.assistant.application.ports.budgets_reader import (
    AccountCapView,
    BudgetsView,
    CapView,
    CategoryCapView,
    PocketCapView,
)
from src.modules.assistant.application.ports.categories_reader import CategoryView
from src.modules.assistant.application.ports.goals_reader import GoalView
from src.modules.assistant.application.ports.movements_reader import MovementRowView
from src.modules.assistant.application.ports.subscriptions_reader import (
    SubscriptionsView,
    SubscriptionView,
    UpcomingChargeView,
)
from src.modules.assistant.application.ports.users_reader import UserView
from src.modules.assistant.application.services.corte_composer import (
    CorteFacts,
    PlayDraft,
    compose_corte,
    pick_monthly_play,
)
from src.modules.assistant.application.use_cases.compose_monthly_summary import (
    ComposeMonthlySummaryUseCase,
)
from src.modules.assistant.application.use_cases.get_usage import GetUsageUseCase, UsageInputDTO
from src.modules.assistant.application.use_cases.run_monthly_summaries import (
    RunMonthlySummariesUseCase,
)
from src.modules.assistant.domain.entities.agent_output import MONTHLY_SUMMARY
from tests.unit.assistant.fakes import (
    PLAN_LIMITS,
    USER_ID,
    FakeAgentOutputRepository,
    FakeUsageCounters,
    agent_output,
)
from tests.unit.assistant.story_builders import (
    CATEGORIES,
    RowsMovementsReader,
    days_of,
    empty_month,
    every_day,
    in_month,
    month_summary,
    repeat,
    row,
)

PERIOD = "2026-07"
NOW = datetime(2026, 8, 1, 6, 0, 0, tzinfo=UTC)


class FixedClock:
    def now(self) -> datetime:
        return NOW


def july_rows() -> list[MovementRowView]:
    days = every_day(PERIOD)
    return [
        row("2026-07-04", 500_000, "Éxito", "mercado"),
        row("2026-07-18", 200_000, "Uber", "transporte"),
        row("2026-07-11", 300_000, "Rappi", "domi"),
        row("2026-07-25", 250_000, "Arriendo bodega", None),
        *repeat(days[:12], 6_000, "Tinto", "cafe"),
    ]


def june_rows() -> list[MovementRowView]:
    return [
        row("2026-06-06", 600_000, "Éxito", "mercado"),
        row("2026-06-13", 200_000, "Rappi", "domi"),
        row("2026-06-20", 400_000, "Uber", "transporte"),
    ]


def no_history() -> tuple:
    return (empty_month("2026-06"), empty_month("2026-05"), empty_month("2026-04"))


def cap(cid: str, target: int, spent: int, *, bid: str = "b-1") -> CategoryCapView:
    over = spent - target if spent > target else None
    return CategoryCapView(
        id=bid,
        category_id=cid,
        target=target,
        spent=spent,
        remaining=target - spent,
        over=over,
        used=spent / target,
    )


def budgets(
    *,
    month: CapView | None = None,
    categories: tuple[CategoryCapView, ...] = (),
    pockets: tuple[PocketCapView, ...] = (),
    accounts: tuple[AccountCapView, ...] = (),
) -> BudgetsView:
    return BudgetsView(
        period=PERIOD,
        days_left=1,
        month=month,
        categories=categories,
        pockets=pockets,
        accounts=accounts,
    )


def goal(*, pct: float = 0.64, archived: bool = False) -> GoalView:
    return GoalView(
        id="g-1",
        name="Viaje",
        target=5_000_000,
        saved=int(5_000_000 * pct),
        pct=pct,
        achieved=False,
        archived=archived,
        target_date="2026-12-31",
        projected_on=None,
        needed_per_month=400_000,
    )


def facts(**overrides: object) -> CorteFacts:
    rows = [*june_rows(), *july_rows()]
    base: dict[str, object] = {
        "period": PERIOD,
        "currency": "COP",
        "summary": month_summary(rows, PERIOD),
        "previous_months": (
            month_summary(rows, "2026-06"),
            empty_month("2026-05"),
            empty_month("2026-04"),
        ),
        "days": days_of(in_month(rows, PERIOD)),
        "previous_days": {"2026-06": days_of(in_month(rows, "2026-06"))},
        "window": tuple(rows),
        "categories": CATEGORIES,
        "budgets": budgets(),
        "goals": (goal(),),
        "tier": "free",
        "category_caps_free_limit": 2,
        "user_key": str(USER_ID),
    }
    base.update(overrides)
    return CorteFacts(**base)  # type: ignore[arg-type]


def slides_of(f: CorteFacts, play: tuple[str, PlayDraft] | None = None) -> dict[str, dict]:
    composed = compose_corte(f, play)
    MONTHLY_PAYLOAD_ADAPTER.validate_python({"version": 2, "slides": composed.slides})
    return {s["type"]: s for s in composed.slides}


def subscription(sid: str, name: str, amount: int, first: str) -> SubscriptionView:
    return SubscriptionView(
        id=sid,
        name=name,
        amount=amount,
        frequency="monthly",
        next_charge_on=None,
        first_charge_on=first,
    )


def upcoming(sid: str, name: str, amount: int, due_on: str) -> UpcomingChargeView:
    return UpcomingChargeView(
        subscription_id=sid,
        subscription_name=name,
        amount=amount,
        due_on=due_on,
        status="scheduled",
        charge_id=None,
    )


# --- the adaptive playlist ---


def test_a_full_month_plays_all_ten_stories_in_order() -> None:
    rows = [*june_rows(), *july_rows()]
    full = facts(
        summary=month_summary(rows, PERIOD, income=3_000_000),
        previous_months=(
            month_summary(rows, "2026-06", income=2_800_000),
            empty_month("2026-05"),
            empty_month("2026-04"),
        ),
        window=(*rows, row("2026-07-10", 44_900, "Netflix", "subs", subscription_id="sub-n")),
        budgets=budgets(categories=(cap("mercado", 600_000, 500_000),)),
        subscriptions=SubscriptionsView(
            monthly_total=44_900,
            yearly_total=538_800,
            subscriptions=(subscription("sub-n", "Netflix", 44_900, "2025-01-10"),),
        ),
    )
    play = ("p-1", PlayDraft(action="set_month_cap", params={"target": 1_400_000}))
    composed = compose_corte(full, play)
    MONTHLY_PAYLOAD_ADAPTER.validate_python({"version": 2, "slides": composed.slides})
    assert [s["type"] for s in composed.slides] == [
        "month_line",
        "income_vs_spend",
        "categories",
        "small_purchases",
        "weekdays",
        "caps",
        "fixed_charges",
        "mode",
        "next_month",
        "share",
    ]
    assert all(s["text"] for s in composed.slides)
    assert composed.plays[0].text  # the play's sentence is a template too


def test_a_story_with_nothing_to_say_does_not_play() -> None:
    lonely = [row("2026-07-10", 50_000, "Uber", "transporte") for _ in range(3)]
    thin = facts(
        summary=month_summary(lonely, PERIOD),
        previous_months=no_history(),
        days=days_of(lonely),
        previous_days={},
        window=tuple(lonely),
        goals=(),
    )
    # No income, no small purchases, one weekday, no caps, no charges, no mode,
    # nothing committed and no play: the cover, the categories and the share card.
    assert list(slides_of(thin)) == ["month_line", "categories", "share"]


def test_the_cover_says_first_month_and_draws_one_line() -> None:
    line = slides_of(facts(previous_months=no_history(), previous_days={}))["month_line"]
    assert [m["period"] for m in line["months"]] == ["2026-07"]
    assert line["deltas"] == []
    assert "primer mes" in line["text"]
    assert len(line["months"][0]["daily"]) == 31
    assert sum(line["months"][0]["daily"]) == line["months"][0]["total"] == 1_322_000
    assert line["months"][0]["avg_per_day"] == 42_645


def test_the_second_month_compares_and_says_so() -> None:
    line = slides_of(facts())["month_line"]
    assert [m["period"] for m in line["months"]] == ["2026-06", "2026-07"]
    assert line["deltas"] == [{"period": "2026-06", "pct": 0.1017}]  # 1.322M vs 1.2M
    assert "junio" in line["text"]
    english = slides_of(facts(language="en"))["month_line"]["text"]
    assert "June" in english
    assert english != line["text"]


def test_the_line_stops_at_the_first_untracked_month() -> None:
    rows = [*june_rows(), *july_rows(), row("2026-04-04", 90_000, "Éxito", "mercado")]
    gap = facts(
        previous_months=(
            month_summary(rows, "2026-06"),
            empty_month("2026-05"),
            month_summary(rows, "2026-04"),
        )
    )
    line = slides_of(gap)["month_line"]
    assert [m["period"] for m in line["months"]] == ["2026-06", "2026-07"]


def test_income_story_only_with_income_and_compares_only_with_one() -> None:
    assert "income_vs_spend" not in slides_of(facts())

    rows = [*june_rows(), *july_rows()]
    with_income = facts(summary=month_summary(rows, PERIOD, income=2_000_000))
    story = slides_of(with_income)["income_vs_spend"]
    assert (story["income"], story["expense"], story["left"]) == (2_000_000, 1_322_000, 678_000)
    assert story["left_pct"] == 0.339
    assert story["previous_left_pct"] is None  # June had no income registered

    both = facts(
        summary=month_summary(rows, PERIOD, income=2_000_000),
        previous_months=(
            month_summary(rows, "2026-06", income=1_500_000),
            empty_month("2026-05"),
            empty_month("2026-04"),
        ),
    )
    assert slides_of(both)["income_vs_spend"]["previous_left_pct"] == 0.2


def test_categories_compare_against_their_own_average() -> None:
    items = slides_of(facts())["categories"]["items"]
    assert [(i["category_id"], i["amount"]) for i in items] == [
        ("mercado", 500_000),
        ("domi", 300_000),
        ("transporte", 200_000),
    ]
    assert items[0]["icon"] == "shopping-cart"
    assert (items[1]["avg_3m"], items[1]["delta_pct"]) == (200_000, 0.5)

    first = facts(previous_months=no_history())
    assert slides_of(first)["categories"]["items"][0]["avg_3m"] is None


def test_small_purchases_story_with_groups_and_its_repeated_label() -> None:
    small = slides_of(facts())["small_purchases"]
    assert (small["threshold"], small["count"], small["total"]) == (10_000, 12, 72_000)
    assert small["groups"] == [{"name": "Café", "count": 12, "total": 72_000}]
    assert small["top_repeated"] == {"label": "Tinto", "count": 12, "total": 72_000}
    assert small["days_equiv"] == 2  # 72.000 over 42.645 a day


def test_weekdays_average_per_occurrence() -> None:
    weekdays = slides_of(facts())["weekdays"]
    assert len(weekdays["avg"]) == 7
    assert weekdays["top_day"] == 5  # Saturdays: Éxito and Rappi
    assert "sábado" in weekdays["text"]


def test_caps_cover_categories_pockets_and_accounts_by_name() -> None:
    accounts = AccountsView(
        currency="COP",
        net_balance=0,
        debit_total=0,
        cash_total=0,
        card_debt_total=0,
        accounts=(
            AccountView(
                id="acc-1",
                name="Nequi",
                kind="debit",
                balance=1,
                free=1,
                pockets=(PocketView(id="pk-1", name="Salidas", balance=1),),
            ),
        ),
        credit_cards=(),
    )
    capped = facts(
        budgets=budgets(
            categories=(cap("domi", 250_000, 300_000),),
            pockets=(
                PocketCapView(
                    id="b-p",
                    pocket_id="pk-1",
                    account_id="acc-1",
                    target=250_000,
                    spent=208_000,
                    remaining=42_000,
                    over=None,
                    used=0.83,
                ),
            ),
            accounts=(
                AccountCapView(
                    id="b-a",
                    account_id="acc-1",
                    target=2_000_000,
                    spent=1_200_000,
                    remaining=800_000,
                    over=None,
                    used=0.6,
                ),
            ),
        ),
        accounts=accounts,
    )
    caps = slides_of(capped)["caps"]
    assert [(i["name"], i["scope"], i["held"], i["over_by"]) for i in caps["items"]] == [
        ("Domicilios", "category", False, 50_000),
        ("Salidas", "pocket", True, 0),
        ("Nequi", "account", True, 0),
    ]
    assert "Domicilios" in caps["text"]


def test_no_caps_no_caps_story() -> None:
    assert "caps" not in slides_of(facts())


def test_fixed_charges_mark_what_is_new_this_month() -> None:
    rows = [*june_rows(), *july_rows()]
    charged = facts(
        window=(
            *rows,
            row("2026-07-12", 110_000, "Gym", "subs", subscription_id="sub-gym"),
            row("2026-07-08", 44_900, "Netflix", "subs", subscription_id="sub-n"),
        ),
        subscriptions=SubscriptionsView(
            monthly_total=154_900,
            yearly_total=1_858_800,
            subscriptions=(
                subscription("sub-gym", "Gimnasio", 110_000, "2026-07-12"),
                subscription("sub-n", "Netflix", 44_900, "2024-01-08"),
            ),
        ),
    )
    fixed = slides_of(charged)["fixed_charges"]
    assert fixed["items"] == [
        {"name": "Gimnasio", "amount": 110_000, "is_new": True},
        {"name": "Netflix", "amount": 44_900, "is_new": False},
    ]
    assert (fixed["monthly_total"], fixed["yearly_total"]) == (154_900, 1_858_800)
    assert fixed["pct_of_spend"] == round(154_900 / 1_322_000, 4)
    assert "Gimnasio" in fixed["text"]
    # Subscription charges are never "small purchases".
    assert slides_of(charged)["small_purchases"]["count"] == 12


def test_the_mode_names_itself_and_brings_three_traits() -> None:
    weekend = [
        row("2026-07-04", 500_000, "Éxito", "mercado"),
        row("2026-07-07", 100_000, "Uber", "transporte"),
        row("2026-07-11", 300_000, "Rappi", "domi"),
    ]
    weekend_month = facts(
        summary=month_summary(weekend, PERIOD),
        previous_months=no_history(),
        previous_days={},
        days=days_of(weekend),
        window=tuple(weekend),
    )
    mode = slides_of(weekend_month)["mode"]
    assert mode["key"] == "fin_de_semana"  # Saturdays: 800.000 of 900.000
    assert [t["key"] for t in mode["traits"]] == ["weekend_pct", "top_day", "avg_per_day"]
    assert [t["text"] for t in mode["traits"]][1] == "Sábados intensos"
    assert "89" in mode["text"]


def test_no_mode_means_no_story_and_a_share_card_without_one() -> None:
    # Weekdays only, no caps, no history to compare: no rule holds.
    calm = [row(d, 100_000, "Éxito", "mercado") for d in ("2026-07-06", "2026-07-07", "2026-07-08")]
    plain = facts(
        summary=month_summary(calm, PERIOD),
        previous_months=no_history(),
        days=days_of(calm),
        previous_days={},
        window=tuple(calm),
    )
    slides = slides_of(plain)
    assert "mode" not in slides
    assert slides["share"]["mode_key"] is None


def test_cravings_growing_make_an_antojos_month() -> None:
    june = [row("2026-06-02", 100_000, "Rappi", "domi"), row("2026-06-03", 500_000, "X", "hogar")]
    july = [row("2026-07-01", 200_000, "Rappi", "domi"), row("2026-07-02", 400_000, "X", "hogar")]
    rows = [*june, *july]
    month = facts(
        summary=month_summary(rows, PERIOD),
        previous_months=(month_summary(rows, "2026-06"), empty_month("2026-05"), no_history()[2]),
        days=days_of(july),
        previous_days={"2026-06": days_of(june)},
        window=tuple(rows),
        categories=(*CATEGORIES, CategoryView(id="x", name="Hogar", flow="expense")),
    )
    assert slides_of(month)["mode"]["key"] == "antojos"


def test_next_month_lists_whats_committed_and_carries_the_play() -> None:
    charges = (
        upcoming("s-2", "Spotify", 26_900, "2026-08-15"),
        upcoming("s-1", "Netflix", 44_900, "2026-08-08"),
    )
    play = ("p-1", PlayDraft(action="set_month_cap", params={"target": 1_400_000}))
    next_month = slides_of(facts(next_charges=charges), play)["next_month"]
    assert next_month["items"] == [
        {"name": "Netflix", "amount": 44_900, "due_on": "2026-08-08"},
        {"name": "Spotify", "amount": 26_900, "due_on": "2026-08-15"},
    ]
    assert (next_month["committed_total"], next_month["play_id"]) == (71_800, "p-1")
    assert "agosto" in next_month["text"].lower()


def test_the_share_card_carries_percentages_never_amounts() -> None:
    share = slides_of(facts())["share"]
    assert share["headline_pct"] == 0.1017
    assert [c["name"] for c in share["top3"]] == ["Mercado", "Domicilios", "Transporte"]
    assert share["top3"][0]["pct"] == round(500_000 / 1_322_000, 4)
    assert share["small_count"] == 12
    assert share["top_day"] == 5
    assert set(share) == {
        "type",
        "id",
        "text",
        "mode_key",
        "headline_pct",
        "top3",
        "small_count",
        "top_day",
    }
    assert slides_of(facts(previous_months=no_history()))["share"]["headline_pct"] is None


def test_the_same_user_and_month_always_reads_the_same() -> None:
    first = compose_corte(facts(), None).slides
    again = compose_corte(facts(), None).slides
    assert first == again
    others = [compose_corte(facts(user_key=f"user-{i}"), None).slides for i in range(6)]
    assert any([s["text"] for s in o] != [s["text"] for s in first] for o in others)


# --- the deterministic play ---


def test_broken_cap_wins_and_raises_to_a_nice_number() -> None:
    broken = facts(
        budgets=budgets(
            categories=(
                cap("mercado", 300_000, 487_450, bid="b-mercado"),
                cap("transporte", 200_000, 150_000, bid="b-transporte"),
            )
        )
    )
    assert pick_monthly_play(broken) == PlayDraft(
        action="raise_category_cap",
        params={
            "budget_id": "b-mercado",
            "category_id": "mercado",
            "category_name": "Mercado",
            "current_target": 300_000,
            "target": 490_000,
        },
    )


def test_a_cap_blown_without_a_projection_is_still_broken() -> None:
    # Budgets reports `over` as a PROJECTION and leaves it null in the first days
    # of a month. A cap already past 100% must still be raised to the real spend.
    blown = CategoryCapView(
        id="b-mercado",
        category_id="mercado",
        target=300_000,
        spent=420_000,
        remaining=-120_000,
        over=None,
        used=1.4,
    )
    draft = pick_monthly_play(facts(budgets=budgets(categories=(blown,))))
    assert draft is not None
    assert draft.action == "raise_category_cap"
    assert draft.params["target"] == 420_000


def test_biggest_uncapped_category_gets_a_cap_with_goal_link() -> None:
    draft = pick_monthly_play(facts())
    assert draft is not None
    assert draft.action == "set_category_cap"
    assert draft.params["category_id"] == "mercado"
    assert draft.params["target"] == 450_000  # 0.9 · 500k, already nice
    assert draft.params["linked_goal_id"] == "g-1"
    assert draft.reason == "no_caps"  # the user has none yet: the sentence says so


def test_free_tier_without_slots_falls_through_to_month_cap() -> None:
    full = facts(
        budgets=budgets(
            categories=(
                cap("arriendo", 900_000, 100_000, bid="b-a"),
                cap("hogar", 400_000, 100_000, bid="b-m"),
            )
        )
    )
    assert pick_monthly_play(full) == PlayDraft(
        action="set_month_cap", params={"target": 1_400_000}
    )


def test_nothing_to_play_when_all_is_capped() -> None:
    month = CapView(
        id="b-g",
        target=2_000_000,
        spent=1_322_000,
        remaining=678_000,
        per_day=None,
        projected=None,
        over=None,
        used=0.655,
    )
    covered = facts(
        budgets=budgets(
            month=month,
            categories=(
                cap("mercado", 600_000, 500_000, bid="b-c"),
                cap("transporte", 300_000, 200_000, bid="b-t"),
            ),
        )
    )
    assert pick_monthly_play(covered) is None


# --- the compose use case ---


def user(uid: UUID = USER_ID, language: str = "es") -> UserView:
    return UserView(
        user_id=uid,
        tier="free",
        language=language,
        currency="COP",
        objective=None,
        timezone="America/Bogota",
    )


class StubBudgetsReader:
    def __init__(self) -> None:
        self.asked_today: str | None = None

    async def snapshot(self, user_id: UUID, currency: str, today: str) -> BudgetsView:
        self.asked_today = today
        return budgets()


class StubGoalsReader:
    def __init__(self) -> None:
        self.asked_today: str | None = None

    async def snapshot(self, user_id: UUID, currency: str, today: str) -> tuple[GoalView, ...]:
        self.asked_today = today
        return (goal(),)


class StubCategoriesReader:
    async def all(self, user_id: UUID) -> tuple[CategoryView, ...]:
        return CATEGORIES


class StubSubscriptionsReader:
    def __init__(self) -> None:
        self.asked: list[tuple[str, str]] = []

    async def subscriptions(self, user_id: UUID, currency: str, today: str) -> SubscriptionsView:
        return SubscriptionsView(monthly_total=0, yearly_total=0, subscriptions=())

    async def upcoming_charges(
        self, user_id: UUID, currency: str, date_from: str, date_to: str, limit: int = 10
    ) -> tuple[UpcomingChargeView, ...]:
        self.asked.append((date_from, date_to))
        return (upcoming("s-1", "Netflix", 44_900, "2026-08-08"),)


class ExplodingAccountsReader:
    """The Corte only reads accounts to name pocket and account caps."""

    async def overview(self, user_id: UUID, currency: str) -> AccountsView:
        raise AssertionError("no pocket or account caps: accounts must not be read")


def build_compose(
    outputs: FakeAgentOutputRepository, movements: RowsMovementsReader
) -> tuple[
    ComposeMonthlySummaryUseCase, StubBudgetsReader, StubGoalsReader, StubSubscriptionsReader
]:
    budgets_reader, goals_reader = StubBudgetsReader(), StubGoalsReader()
    subscriptions_reader = StubSubscriptionsReader()
    use_case = ComposeMonthlySummaryUseCase(
        outputs=outputs,
        movements_reader=movements,  # type: ignore[arg-type]
        budgets_reader=budgets_reader,
        goals_reader=goals_reader,
        categories_reader=StubCategoriesReader(),
        subscriptions_reader=subscriptions_reader,
        accounts_reader=ExplodingAccountsReader(),
        clock=FixedClock(),
        category_caps_free_limit=2,
    )
    return use_case, budgets_reader, goals_reader, subscriptions_reader


def test_the_use_case_has_no_model_and_no_action_log() -> None:
    fields = {f.name for f in dataclasses.fields(ComposeMonthlySummaryUseCase)}
    assert not fields & {"agent_model", "action_log", "pricing", "model_name"}


async def test_compose_stores_a_validated_v2_corte_with_its_play() -> None:
    outputs = FakeAgentOutputRepository()
    movements = RowsMovementsReader([*june_rows(), *july_rows()])
    use_case, budgets_reader, goals_reader, subscriptions = build_compose(outputs, movements)

    output_id = await use_case.execute(user(), PERIOD)

    assert output_id is not None
    stored = outputs.outputs[output_id]
    assert stored.payload["version"] == 2
    slide_types = [s["type"] for s in stored.payload["slides"]]
    assert slide_types[0] == "month_line"
    assert slide_types[-1] == "share"
    MONTHLY_PAYLOAD_ADAPTER.validate_python(stored.payload)
    assert len(stored.plays) == 1
    assert stored.plays[0].action == "set_category_cap"
    assert stored.plays[0].text  # a template, not a model
    next_month = next(s for s in stored.payload["slides"] if s["type"] == "next_month")
    assert next_month["play_id"] == stored.plays[0].id
    # Budgets answered about the month under review; goals about the real today.
    assert budgets_reader.asked_today == "2026-07-31"
    assert goals_reader.asked_today == "2026-08-01"
    assert subscriptions.asked == [("2026-08-01", "2026-08-31")]
    # The small-purchase window is read month by month (May, June, July).
    assert movements.list_calls == [
        ("2026-05-01", "2026-05-31", "expense"),
        ("2026-06-01", "2026-06-30", "expense"),
        ("2026-07-01", "2026-07-31", "expense"),
    ]


async def test_compose_skips_thin_months() -> None:
    outputs = FakeAgentOutputRepository()
    use_case, *_ = build_compose(
        outputs, RowsMovementsReader([row("2026-07-02", 1_000), row("2026-07-03", 1_000)])
    )

    assert await use_case.execute(user(), PERIOD) is None
    assert outputs.outputs == {}


async def test_compose_skips_when_the_period_already_exists() -> None:
    outputs = FakeAgentOutputRepository()
    await outputs.add(agent_output(kind=MONTHLY_SUMMARY, period=PERIOD))
    movements = RowsMovementsReader(july_rows())
    use_case, *_ = build_compose(outputs, movements)

    assert await use_case.execute(user(), PERIOD) is None
    assert movements.list_calls == []


async def test_english_users_get_english_stories() -> None:
    outputs = FakeAgentOutputRepository()
    use_case, *_ = build_compose(outputs, RowsMovementsReader([*june_rows(), *july_rows()]))

    output_id = await use_case.execute(user(language="en"), PERIOD)

    assert output_id is not None
    cover = outputs.outputs[output_id].payload["slides"][0]
    # The cover title already names the month; the sentence names one of the two, in English.
    assert "June" in cover["text"] or "July" in cover["text"]


# --- the sweep ---


class FakeUsersReader:
    def __init__(self, *users: UserView) -> None:
        self.users = users

    async def list_users(self, tier: str | None = None) -> tuple[UserView, ...]:
        return tuple(u for u in self.users if tier is None or u.tier == tier)


class ScriptedCompose:
    """Stands in for ComposeMonthlySummaryUseCase: user → id | None | raise."""

    def __init__(self, script: dict[UUID, str | None | Exception]) -> None:
        self.script = script
        self.periods: list[str] = []

    async def execute(self, user: UserView, period: str) -> str | None:
        self.periods.append(period)
        result = self.script[user.user_id]
        if isinstance(result, Exception):
            raise result
        return result


async def test_sweep_counts_and_survives_failures() -> None:
    ok = user(UUID("00000000-0000-0000-0000-000000000001"))
    thin = user(UUID("00000000-0000-0000-0000-000000000002"))
    broken = user(UUID("00000000-0000-0000-0000-000000000003"))
    compose = ScriptedCompose(
        {ok.user_id: "out-1", thin.user_id: None, broken.user_id: RuntimeError("boom")}
    )
    sweep = RunMonthlySummariesUseCase(
        users_reader=FakeUsersReader(ok, thin, broken),
        compose=compose,  # type: ignore[arg-type]
        clock=FixedClock(),
    )

    counts = await sweep.execute()

    assert counts == {"generated": 1, "skipped": 1, "failed": 1}
    assert compose.periods == [PERIOD, PERIOD, PERIOD]  # Aug 1 reviews July


async def test_hu47_composing_the_corte_on_the_free_plan_leaves_the_usage_counters_alone() -> None:
    """HU-47 · «El cierre no consume mi cuota»: en plan gratuito, recibir el cierre del
    mes no incrementa ningún contador de uso.

    The use case has no dependency on the counters (nor on a model: the Corte is
    templates only), so the proof reads the counters the way the app does, through
    `GetUsageUseCase`, before and after a real composition."""
    counters = FakeUsageCounters(registrations_used=7, messages_used=4)
    meter = GetUsageUseCase(usage_counters=counters, plan_limits=PLAN_LIMITS)
    usage_input = UsageInputDTO(user_id=USER_ID, tier="free", today="2026-08-01")
    before = await meter.execute(usage_input)

    outputs = FakeAgentOutputRepository()
    use_case, *_ = build_compose(outputs, RowsMovementsReader([*june_rows(), *july_rows()]))

    assert user().tier == "free"
    output_id = await use_case.execute(user(), PERIOD)

    after = await meter.execute(usage_input)
    assert output_id is not None  # the corte really was composed
    assert counters.consumed == []
    assert after == before
    assert (after.registrations.used, after.messages.used) == (7, 4)
