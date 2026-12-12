"""Tu modo del mes — one word for the month, earned by a rule, never invented.

The modes are tried IN ORDER and the first that holds wins:

1. `hormiga` — the small-purchases story played and counted 30 or more.
2. `mano_firme` — the user has caps and every one held; when the month had income
   registered, they also kept 15 % or more of it.
3. `fin_de_semana` — Saturday + Sunday took more than 40 % of the month's expense.
4. `piloto_automatico` — subscription charges were more than 35 % of the expense.
5. `antojos` — the cravings categories (deliveries, eating out, coffee: see
   `ANTOJO_*`) grew more than 30 % over their own three-month average, together.
6. `ahorro` — the month's expense is 15 % or more below the three-month average.

No mode holds → no mode story (and the share card goes without one). Anything about
"saved" is said only when the month has income registered: without it there is no
honest denominator.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Final

from src.modules.assistant.application.ports.categories_reader import CategoryView
from src.modules.assistant.application.services.small_purchases import fold_text

HORMIGA: Final[str] = "hormiga"
MANO_FIRME: Final[str] = "mano_firme"
FIN_DE_SEMANA: Final[str] = "fin_de_semana"
PILOTO_AUTOMATICO: Final[str] = "piloto_automatico"
ANTOJOS: Final[str] = "antojos"
AHORRO: Final[str] = "ahorro"
MODES: Final[tuple[str, ...]] = (
    HORMIGA,
    MANO_FIRME,
    FIN_DE_SEMANA,
    PILOTO_AUTOMATICO,
    ANTOJOS,
    AHORRO,
)

HORMIGA_MIN_COUNT: Final[int] = 30
MANO_FIRME_MIN_SAVED: Final[float] = 0.15
WEEKEND_MIN_SHARE: Final[float] = 0.40
FIXED_MIN_SHARE: Final[float] = 0.35
ANTOJOS_MIN_GROWTH: Final[float] = 0.30
AHORRO_MIN_DROP: Final[float] = 0.15

ANTOJO_CATEGORY_IDS: Final[frozenset[str]] = frozenset({"domi", "comida", "cafe"})
"""The standard catalog's cravings: Domicilios, Comida fuera, Café."""
ANTOJO_NAMES: Final[frozenset[str]] = frozenset(
    {
        "domicilios",
        "domicilio",
        "comida fuera",
        "comidas fuera",
        "salidas",
        "restaurantes",
        "restaurante",
        "comida rapida",
        "comidas rapidas",
        "cafe",
        "antojos",
        "delivery",
        "eating out",
        "restaurants",
        "takeout",
        "coffee",
    }
)
"""Custom categories count by name, folded (case-, accent- and space-blind)."""

TRAIT_ORDER: Final[tuple[str, ...]] = (
    "saved_pct",
    "small_count",
    "caps_held",
    "top_day",
    "weekend_pct",
    "fixed_pct",
    "avg_per_day",
)
"""Fillers after the mode's own traits, so every mode shows three chips."""


def antojo_category_ids(categories: Sequence[CategoryView]) -> frozenset[str]:
    return frozenset(
        c.id
        for c in categories
        if c.flow == "expense"
        and (c.id in ANTOJO_CATEGORY_IDS or fold_text(c.name) in ANTOJO_NAMES)
    )


@dataclass(frozen=True)
class MonthSignals:
    """Every fact a mode may stand on. `None` means "not measurable this month",
    which always fails the rule that needs it."""

    small_count: int | None
    """The small-purchases story's count; `None` when the story did not play."""
    caps_total: int
    caps_held: int
    saved_pct: float | None
    """`(income - expense) / income`; `None` without income registered."""
    weekend_pct: float | None
    fixed_pct: float | None
    """Subscription charges over the month's expense."""
    antojos_growth: float | None
    expense_vs_average: float | None
    """Signed change vs the three-month average expense."""
    top_day: int | None
    avg_per_day: int


def pick_mode(signals: MonthSignals) -> str | None:
    if signals.small_count is not None and signals.small_count >= HORMIGA_MIN_COUNT:
        return HORMIGA
    if (
        signals.caps_total > 0
        and signals.caps_held == signals.caps_total
        and (signals.saved_pct is None or signals.saved_pct >= MANO_FIRME_MIN_SAVED)
    ):
        return MANO_FIRME
    if signals.weekend_pct is not None and signals.weekend_pct > WEEKEND_MIN_SHARE:
        return FIN_DE_SEMANA
    if signals.fixed_pct is not None and signals.fixed_pct > FIXED_MIN_SHARE:
        return PILOTO_AUTOMATICO
    if signals.antojos_growth is not None and signals.antojos_growth > ANTOJOS_MIN_GROWTH:
        return ANTOJOS
    if signals.expense_vs_average is not None and signals.expense_vs_average <= -AHORRO_MIN_DROP:
        return AHORRO
    return None


_OWN_TRAITS: Final[Mapping[str, tuple[str, ...]]] = {
    HORMIGA: ("small_count",),
    MANO_FIRME: ("caps_held", "saved_pct"),
    FIN_DE_SEMANA: ("weekend_pct", "top_day"),
    PILOTO_AUTOMATICO: ("fixed_pct",),
    ANTOJOS: ("antojos_growth",),
    AHORRO: ("expense_vs_average",),
}


def _trait_value(key: str, signals: MonthSignals) -> int | float | None:
    if key == "small_count":
        return signals.small_count
    if key == "caps_held":
        return signals.caps_held if signals.caps_total > 0 else None
    values: Mapping[str, int | float | None] = {
        "saved_pct": signals.saved_pct,
        "weekend_pct": signals.weekend_pct,
        "fixed_pct": signals.fixed_pct if signals.fixed_pct else None,
        "antojos_growth": signals.antojos_growth,
        "expense_vs_average": signals.expense_vs_average,
        "top_day": signals.top_day,
        "avg_per_day": signals.avg_per_day,
    }
    return values[key]


def mode_traits(mode: str, signals: MonthSignals) -> tuple[tuple[str, int | float], ...]:
    """Three `(key, value)` that justify the mode: its own first, then fillers in
    `TRAIT_ORDER`, skipping whatever this month cannot measure."""
    traits: list[tuple[str, int | float]] = []
    for key in (*_OWN_TRAITS[mode], *TRAIT_ORDER):
        if len(traits) == 3:
            break
        if any(existing == key for existing, _ in traits):
            continue
        value = _trait_value(key, signals)
        if value is not None:
            traits.append((key, round(value, 4) if isinstance(value, float) else value))
    return tuple(traits)
