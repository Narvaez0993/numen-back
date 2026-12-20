"""The stories' words: es/en templates for every case, a stable variant per user and
period, and the formatting a sentence needs (money, percentages, dates)."""

import string

import pytest

from src.modules.assistant.application.dto.plays import MAX_PLAY_TEXT
from src.modules.assistant.application.dto.slides import MAX_SLIDE_TEXT
from src.modules.assistant.application.services.story_texts import (
    EN,
    ES,
    NBSP,
    TEMPLATES,
    Voice,
    clip,
    day_and_month,
    lang_of,
    money,
    percent,
    pick_variant,
    play_text,
    render,
)

LONGEST = "x" * 40
WORST_CASE: dict[str, object] = {
    # Every field a template may use, at its longest believable width.
    **{
        name: clip(LONGEST)
        for name in ("name", "names", "label", "new", "category", "goal", "Top", "top")
    },
    **dict.fromkeys(("Day", "day", "top_plural", "Top_plural"), "miércoles"),
    **dict.fromkeys(("low_plural", "Low_plural"), "miércoles"),
    **dict.fromkeys(("Month", "month", "Prev", "prev"), "septiembre"),
    **dict.fromkeys(
        (
            "amount",
            "current",
            "expense",
            "income",
            "left",
            "monthly",
            "over",
            "per_day",
            "target",
            "threshold",
            "total",
            "without",
        ),
        "$1.234.567.890",
    ),
    "names": ", ".join([clip(LONGEST)] * 3),
    "pct": f"100{NBSP}%",
    "prev_pct": f"100{NBSP}%",
    "count": 999,
    "n": 999,
    "held": 99,
    "days": "99 días",
    "date": "30 de septiembre",
    "until": "30 de septiembre",
}


def test_every_case_speaks_both_languages_in_three_or_four_variants() -> None:
    for key, by_lang in TEMPLATES.items():
        assert set(by_lang) == {ES, EN}, key
        for lang, variants in by_lang.items():
            assert 3 <= len(variants) <= 4, (key, lang)
            assert len(set(variants)) == len(variants), (key, lang)


def test_both_languages_of_a_case_use_the_same_fields_modulo_capitals() -> None:
    def fields(template: str) -> set[str]:
        return {f.lower() for _, f, _, _ in string.Formatter().parse(template) if f}

    for key, by_lang in TEMPLATES.items():
        spanish = set().union(*(fields(t) for t in by_lang[ES]))
        english = set().union(*(fields(t) for t in by_lang[EN]))
        assert spanish == english, key


def test_every_variant_renders_and_fits_even_at_its_longest() -> None:
    for key, by_lang in TEMPLATES.items():
        for variants in by_lang.values():
            for template in variants:
                text = template.format(**WORST_CASE)
                limit = MAX_PLAY_TEXT if key.startswith("play.") else MAX_SLIDE_TEXT // 2
                assert len(text) <= limit, (key, text)


def test_the_variant_is_stable_across_runs_and_varies_across_users_and_months() -> None:
    # Pinned values: sha256, not the salted builtin `hash` (which changes per process).
    user_1 = "00000000-0000-0000-0000-000000000001"
    user_2 = "00000000-0000-0000-0000-000000000002"
    assert pick_variant(f"{user_1}|2026-07", "month_line.more", 4) == 1
    assert pick_variant(f"{user_2}|2026-07", "month_line.more", 4) == 3
    seeds = {f"user-{i}|2026-07" for i in range(40)}
    assert len({pick_variant(s, "month_line.more", 4) for s in seeds}) == 4

    words = {"Month": "Julio", "month": "julio", "Prev": "Junio", "prev": "junio", "pct": "8 %"}
    assert render("month_line.more", ES, f"{user_1}|2026-07", **words) == render(
        "month_line.more", ES, f"{user_1}|2026-07", **words
    )


def test_money_reads_like_its_currency_writes_it_in_either_language() -> None:
    assert money(653_700, "COP", ES) == "$653.700"
    assert money(653_700, "COP", EN) == "$653.700"
    assert money(-77_750, "COP", ES) == "-$77.750"
    assert money(123_450, "USD", EN) == "$1,234.50"
    assert money(123_400, "USD", ES) == "$1,234"
    assert money(123_405, "USD", ES) == "$1,234.05"
    assert money(999, "EUR", EN) == f"9,99{NBSP}€"


def test_percentages_are_whole_absolute_and_typeset_per_language() -> None:
    assert percent(-0.1249, ES) == f"12{NBSP}%"
    assert percent(0.125, EN) == "13%"


def test_dates_and_languages() -> None:
    assert day_and_month("2026-12-19", ES) == "19 de diciembre"
    assert day_and_month("2026-12-19", EN) == "December 19"
    assert lang_of("en") == EN
    assert lang_of("es") == ES
    assert lang_of("pt") == ES  # the product's home language


def test_names_are_clipped_inside_sentences() -> None:
    assert clip("Comida fuera") == "Comida fuera"
    clipped = clip("Una categoría con un nombre larguísimo de verdad")
    assert len(clipped) <= 28
    assert clipped.endswith("…")


@pytest.mark.parametrize("lang", [ES, EN])
def test_every_play_has_its_sentence(lang: str) -> None:
    voice = Voice(lang=lang, seed="u|2026-07", currency="COP")
    texts = [
        play_text(
            voice,
            "set_category_cap",
            {"category_name": "Café", "target": 120_000, "category_id": "cafe"},
            "small",
        ),
        play_text(voice, "set_category_cap", {"category_name": "Café", "target": 120_000}),
        play_text(
            voice, "set_category_cap", {"category_name": "Café", "target": 120_000}, "no_caps"
        ),
        play_text(
            voice,
            "raise_category_cap",
            {"category_name": "Domicilios", "current_target": 300_000, "target": 380_000},
        ),
        play_text(voice, "set_month_cap", {"target": 2_800_000}),
        play_text(voice, "contribute_goal", {"goal_name": "Viaje", "amount": 300_000}),
        play_text(voice, "treat", {"amount": 80_000}),
    ]
    assert all(t and len(t) <= MAX_PLAY_TEXT for t in texts)
    assert "120.000" in texts[0] or "120,000" in texts[0]
    assert "380" in texts[3]
    assert len(set(texts)) == len(texts)
    # An unknown reason falls back to the plain family instead of breaking.
    assert play_text(voice, "treat", {"amount": 80_000}, "mystery") == texts[-1]


def test_spanish_and_english_say_different_things() -> None:
    words = {"Month": "July", "month": "julio", "total": "$1"}
    es = render("month_line.first", ES, "u|2026-07", **words)
    en = render("month_line.first", EN, "u|2026-07", **words)
    assert es != en
