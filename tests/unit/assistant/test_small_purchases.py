"""Lo hormiga: the user's own "small", what counts as a purchase, and when the story
is worth telling."""

from src.modules.assistant.application.services.small_purchases import (
    fold_text,
    group_by_category,
    is_purchase,
    nearest_rank,
    small_purchases,
    small_purchases_story,
    small_threshold,
    threshold_bounds,
    top_repeated,
)
from src.shared.domain.money import SUPPORTED_CURRENCIES
from tests.unit.assistant.story_builders import NAMES, every_day, repeat, row


def amounts(*values: int) -> list:
    return [row("2026-11-10", v) for v in values]


# --- the threshold ---


def test_the_threshold_is_the_30th_percentile_rounded_down_nicely() -> None:
    # 20 purchases from 5.000 up, 4.260 apart: the 30th percentile (nearest rank) is
    # the 6th one, 26.300 — rounded down to two significant digits, 26.000.
    window = amounts(*[5_000 + 4_260 * i for i in range(20)])
    assert nearest_rank([r.amount for r in window], 0.30) == 26_300
    assert small_threshold(window, "COP") == 26_000


def test_the_threshold_is_clamped_per_currency() -> None:
    tiny = amounts(*[1_000] * 12)
    big = amounts(*[200_000] * 12)
    assert small_threshold(tiny, "COP") == 10_000
    assert small_threshold(big, "COP") == 40_000
    # USD is in cents: the band is US$2 - US$10 (the peso band, sized to dollars).
    assert small_threshold(amounts(*[99] * 12), "USD") == 200
    assert small_threshold(amounts(*[9_999] * 12), "USD") == 1_000


def test_every_supported_currency_has_a_band() -> None:
    for code in SUPPORTED_CURRENCIES:
        bounds = threshold_bounds(code)
        assert bounds is not None, code
        floor, ceiling = bounds
        assert 0 < floor < ceiling
        assert small_threshold(amounts(*[1] * 12), code) == floor
    assert threshold_bounds("COP") == (10_000, 40_000)


def test_a_currency_without_a_band_or_too_few_purchases_has_no_threshold() -> None:
    assert small_threshold(amounts(*[5_000] * 12), "JPY") is None
    assert small_threshold(amounts(*[5_000] * 9), "COP") is None


def test_charges_write_offs_and_non_expenses_are_not_purchases() -> None:
    charge = row("2026-11-08", 9_000, "Netflix", "subs", subscription_id="sub-1")
    write_off = row("2026-11-08", 5_000, "Lo que Ana no pagó", None, source_type="debt")
    income = row("2026-11-08", 5_000, "Reembolso", None, type="income")
    card = row("2026-11-08", 7_000, "Tinto", "cafe", source_type="credit_card")
    assert [is_purchase(r) for r in (charge, write_off, income, card)] == [
        False,
        False,
        False,
        True,
    ]
    # Excluded rows don't move the percentile either.
    window = [*amounts(*[8_000] * 10), *[charge] * 30]
    assert small_threshold(window, "COP") == 10_000
    assert small_purchases([charge, card], 10_000) == (card,)


# --- the story ---


def story(rows: list, *, expense: int = 1_000_000) -> object:
    return small_purchases_story(
        rows, threshold=10_000, month_expense=expense, days_in_month=30, category_names=NAMES
    )


def test_the_story_needs_ten_small_purchases_and_five_percent_of_the_month() -> None:
    nine = repeat(every_day("2026-11", 3)[:9], 9_000, "Tinto", "cafe")
    assert story(nine) is None  # 9 purchases

    ten = repeat(every_day("2026-11", 3)[:10], 4_000, "Tinto", "cafe")  # 40.000
    assert story(ten, expense=1_000_000) is None  # 4 % of the month
    told = story(ten, expense=800_000)  # 5 %
    assert told is not None
    assert (told.count, told.total) == (10, 40_000)


def test_days_equiv_is_the_small_total_over_an_average_day() -> None:
    rows = repeat(every_day("2026-11")[:12], 10_000, "Tinto", "cafe")  # 120.000
    told = story(rows, expense=900_000)  # 30.000 a day
    assert told is not None
    assert told.days_equiv == 4


def test_groups_fold_past_four_into_others() -> None:
    days = every_day("2026-11")
    rows = [
        *repeat(days[:6], 5_000, "Tinto", "cafe"),
        *repeat(days[:5], 5_000, "Bus", "transporte"),
        *repeat(days[:4], 5_000, "Tienda", "mercado"),
        *repeat(days[:3], 5_000, "Chicle", "otros"),
        *repeat(days[:2], 5_000, "Propina", None),
    ]
    groups = group_by_category(rows)
    assert [(g.category_id, g.count, g.is_rest) for g in groups] == [
        ("cafe", 6, False),
        ("transporte", 5, False),
        ("mercado", 4, False),
        (None, 5, True),
    ]
    assert groups[-1].total == 25_000


def test_top_repeated_needs_five_and_a_label_other_than_its_category() -> None:
    days = every_day("2026-11")
    tintos = [*repeat(days[:4], 4_000, "tinto ", "cafe"), row(days[5], 4_500, "Tinto", "cafe")]
    found = top_repeated(tintos, NAMES)
    assert found is not None
    assert (found.label, found.count, found.total) == ("Tinto", 5, 20_500)  # latest spelling

    assert top_repeated(tintos[:4], NAMES) is None  # only 4 times

    named_like_category = repeat(days[:7], 4_000, "CAFE", "cafe")  # «Café» inside Café
    assert top_repeated(named_like_category, NAMES) is None


def test_folding_ignores_case_accents_and_spacing() -> None:
    assert fold_text("  Café   con LECHE ") == fold_text("cafe con leche")
