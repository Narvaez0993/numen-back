"""The stories' rules: honest averages, the month's mode, and the week's claims."""

from src.modules.assistant.application.ports.categories_reader import CategoryView
from src.modules.assistant.application.ports.movements_reader import DaySpendView
from src.modules.assistant.application.ports.subscriptions_reader import UpcomingChargeView
from src.modules.assistant.application.services.month_mode import (
    AHORRO,
    ANTOJOS,
    FIN_DE_SEMANA,
    HORMIGA,
    MANO_FIRME,
    PILOTO_AUTOMATICO,
    MonthSignals,
    antojo_category_ids,
    mode_traits,
    pick_mode,
)
from src.modules.assistant.application.services.spending_averages import (
    category_baselines,
    daily_series,
    delta,
    expense_baseline,
    normal_week,
    weekday_averages,
    weekday_extremes,
)
from src.modules.assistant.application.services.week_rules import (
    by_weekday,
    is_one_off,
    money_horizon,
    per_day_budget,
    top_day,
    top_movement,
    without_top,
)
from tests.unit.assistant.story_builders import (
    CATEGORIES,
    empty_month,
    month_summary,
    row,
)

# --- averages ---


def test_weekday_average_divides_by_occurrences_not_a_total() -> None:
    # November 2026 has five Sundays and four Saturdays. 400.000 spread over the
    # Sundays and 400.000 over the Saturdays: Saturday is the pricier DAY.
    sundays = ["2026-11-01", "2026-11-08", "2026-11-15", "2026-11-22", "2026-11-29"]
    saturdays = ["2026-11-07", "2026-11-14", "2026-11-21", "2026-11-28"]
    days = [DaySpendView(day=d, spent=80_000, count=1) for d in sundays] + [
        DaySpendView(day=d, spent=100_000, count=1) for d in saturdays
    ]
    averages = weekday_averages(days, "2026-11")
    assert averages == (0, 0, 0, 0, 0, 100_000, 80_000)
    extremes = weekday_extremes(averages)
    assert (extremes.top_day, extremes.low_day, extremes.ratio) == (5, 0, None)


def test_ratio_compares_the_top_day_with_the_cheapest() -> None:
    extremes = weekday_extremes((30_000, 10_000, 20_000, 20_000, 20_000, 35_000, 20_000))
    assert (extremes.top_day, extremes.low_day, extremes.ratio) == (5, 1, 3.5)


def test_the_daily_series_keeps_zeros_and_the_months_length() -> None:
    series = daily_series([DaySpendView(day="2026-02-03", spent=5_000, count=1)], "2026-02")
    assert len(series) == 28
    assert series[2] == 5_000
    assert sum(series) == 5_000


def test_baselines_average_only_the_tracked_months() -> None:
    october = month_summary([row("2026-10-05", 300_000, "Rappi", "domi")], "2026-10")
    september = month_summary([row("2026-09-05", 100_000, "Éxito", "mercado")], "2026-09")
    august = empty_month("2026-08")  # before the user started: does not count as zero
    history = (october, september, august)

    assert category_baselines(history) == {"domi": 150_000, "mercado": 50_000}
    assert expense_baseline(history) == 200_000
    assert expense_baseline((august,)) is None
    assert delta(240_000, 200_000) == 0.2
    assert delta(100, None) is None
    assert delta(100, 0) is None


def test_the_normal_week_is_the_mean_of_weeks_that_had_spending() -> None:
    days = [
        DaySpendView(day="2026-11-02", spent=300_000, count=2),  # W45
        DaySpendView(day="2026-11-04", spent=100_000, count=1),  # W45
        DaySpendView(day="2026-11-16", spent=200_000, count=1),  # W47 (W46 had nothing)
    ]
    assert normal_week(days) == 300_000
    assert normal_week([]) is None


# --- the month's mode ---


def signals(**overrides: object) -> MonthSignals:
    base: dict[str, object] = {
        "small_count": None,
        "caps_total": 0,
        "caps_held": 0,
        "saved_pct": None,
        "weekend_pct": 0.2,
        "fixed_pct": 0.1,
        "antojos_growth": None,
        "expense_vs_average": None,
        "top_day": 5,
        "avg_per_day": 90_000,
    }
    base.update(overrides)
    return MonthSignals(**base)  # type: ignore[arg-type]


def test_modes_are_tried_in_order() -> None:
    everything = signals(
        small_count=47,
        caps_total=2,
        caps_held=2,
        saved_pct=0.2,
        weekend_pct=0.5,
        fixed_pct=0.4,
        antojos_growth=0.5,
        expense_vs_average=-0.3,
    )
    assert pick_mode(everything) == HORMIGA
    assert pick_mode(signals(**{**everything.__dict__, "small_count": 29})) == MANO_FIRME
    no_caps = {**everything.__dict__, "small_count": None, "caps_total": 0, "caps_held": 0}
    assert pick_mode(signals(**no_caps)) == FIN_DE_SEMANA
    assert pick_mode(signals(**{**no_caps, "weekend_pct": 0.4})) == PILOTO_AUTOMATICO
    calm = {**no_caps, "weekend_pct": 0.4, "fixed_pct": 0.35}
    assert pick_mode(signals(**calm)) == ANTOJOS
    assert pick_mode(signals(**{**calm, "antojos_growth": 0.3})) == AHORRO
    assert pick_mode(signals(**{**calm, "antojos_growth": 0.3, "expense_vs_average": -0.1})) is None


def test_mano_firme_needs_every_cap_and_real_savings_only_with_income() -> None:
    held = {"caps_total": 3, "caps_held": 3}
    assert pick_mode(signals(**held)) == MANO_FIRME  # no income: savings are not asked
    assert pick_mode(signals(**held, saved_pct=0.15)) == MANO_FIRME
    assert pick_mode(signals(**held, saved_pct=0.1)) is None
    assert pick_mode(signals(caps_total=3, caps_held=2)) is None
    assert pick_mode(signals(caps_total=0, caps_held=0)) is None


def test_traits_lead_with_the_modes_own_and_fill_to_three() -> None:
    month = signals(small_count=47, caps_total=4, caps_held=3, saved_pct=0.19)
    assert mode_traits(HORMIGA, month) == (
        ("small_count", 47),
        ("saved_pct", 0.19),
        ("caps_held", 3),
    )
    weekend = signals(weekend_pct=0.52)
    assert mode_traits(FIN_DE_SEMANA, weekend) == (
        ("weekend_pct", 0.52),
        ("top_day", 5),
        ("fixed_pct", 0.1),
    )


def test_cravings_are_the_standard_ones_and_custom_names_alike() -> None:
    custom = (
        *CATEGORIES,
        CategoryView(id="c-1", name="Restaurantes", flow="expense"),
        CategoryView(id="c-2", name="Gimnasio", flow="expense"),
    )
    assert antojo_category_ids(custom) == frozenset({"domi", "comida", "cafe", "c-1"})


# --- the week ---


def test_the_top_day_names_its_biggest_expense_and_the_week_without_it() -> None:
    week = [
        row("2026-12-02", 268_000, "Éxito Laureles", "mercado"),
        row("2026-12-02", 4_500, "Tinto", "cafe"),
        row("2026-12-02", 8_200, "Panadería", "cafe"),
        row("2026-12-05", 112_000, "Bar", "comida"),
        row("2026-12-06", 300_000, "Arriendo", "hogar", type="transfer"),
    ]
    days = by_weekday(week)
    assert days == (0, 0, 280_700, 0, 0, 112_000, 0)  # the transfer never counts
    heaviest = top_day(days)
    movement = top_movement(week, heaviest)
    assert movement is not None
    assert (movement.label, movement.amount, movement.more) == ("Éxito Laureles", 268_000, 2)
    assert without_top(392_700, movement) == 124_700  # 68 % of the week


def test_without_top_only_when_one_expense_weighs_thirty_percent() -> None:
    movement = top_movement([row("2026-12-02", 29_000)], 2)
    assert without_top(100_000, movement) is None
    assert without_top(96_000, movement) == 67_000


def test_a_cap_made_of_one_big_expense_is_one_off() -> None:
    market = [row("2026-12-02", 268_000), row("2026-12-05", 11_200)]
    assert is_one_off(279_200, market) is True
    assert is_one_off(500_000, market) is False  # 54 %
    assert is_one_off(0, []) is False


def test_the_money_must_last_until_next_month_when_its_salary_came_early() -> None:
    plain = [row("2026-12-01", 3_500_000, "Salario", "salario", type="income")]
    early = [row("2026-12-24", 3_500_000, "Salario", "salario", type="income", counts_in="2027-01")]
    assert money_horizon("2026-12-07", plain) == "2026-12-31"
    assert money_horizon("2026-12-26", early) == "2027-01-31"


def charge(due_on: str, amount: int) -> UpcomingChargeView:
    return UpcomingChargeView(
        subscription_id="s",
        subscription_name="Netflix",
        amount=amount,
        due_on=due_on,
        status="scheduled",
        charge_id=None,
    )


def test_per_day_subtracts_the_charges_and_floors_at_zero() -> None:
    charges = [charge("2026-12-08", 85_000), charge("2026-12-12", 115_000)]
    # 25 days from Dec 7 to Dec 31, today included: (1.200.000 - 200.000) / 25
    assert per_day_budget(1_200_000, charges, "2026-12-07", "2026-12-31") == 40_000
    assert per_day_budget(150_000, charges, "2026-12-07", "2026-12-31") == 0
    # A charge after the horizon does not count against it.
    assert per_day_budget(250_000, [charge("2027-01-02", 999_000)], "2026-12-07", "2026-12-31") == (
        10_000
    )
