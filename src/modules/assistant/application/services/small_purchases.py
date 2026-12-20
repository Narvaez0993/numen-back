"""Lo hormiga — the small purchases nobody notices one by one, measured honestly.

What counts as a purchase: an EXPENSE that is not a subscription's charge (those are
«lo que se cobra solo», their own story) and not a debt's write-off (a loss, not a
purchase). Transfers never reach this module — paying a card is a transfer from an
account, so card payments are excluded by reading expenses only.

"Small" is personal: the 30th percentile of the user's own purchases over three
months, rounded down to a figure a person would say, and clamped per currency so a
user who only logs rent cannot call $900.000 "small".
"""

import math
import unicodedata
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Final

from src.modules.assistant.application.ports.movements_reader import MovementRowView
from src.modules.assistant.domain.periods import round_to_nice_down
from src.shared.domain.money import is_supported_currency, scale_cop_constant

SMALL_PERCENTILE: Final[float] = 0.30
MIN_SAMPLE: Final[int] = 10
"""Fewer purchases than this in the window and the percentile is noise: no threshold."""
MIN_SMALL_COUNT: Final[int] = 10
MIN_SHARE_OF_MONTH: Final[float] = 0.05
MAX_GROUPS: Final[int] = 4
MIN_REPEATS: Final[int] = 5

THRESHOLD_BOUNDS_COP: Final[tuple[int, int]] = (10_000, 40_000)
"""The product's home band, in pesos: "small" is never below $10.000 nor above
$40.000. Every other currency gets the same band sized to it."""


def threshold_bounds(currency: str) -> tuple[int, int] | None:
    """The "small" band in `currency`'s minor units — COP's, sized with round
    figures (US$2-US$10, MX$50-MX$200, CLP$2.000-$10.000). `None` only for a
    currency the product does not support: the story simply does not play."""
    if not is_supported_currency(currency):
        return None
    floor, ceiling = THRESHOLD_BOUNDS_COP
    return scale_cop_constant(floor, currency), scale_cop_constant(ceiling, currency)


def fold_text(text: str) -> str:
    """Case-, accent- and spacing-blind form of a label: «Café », «cafe» and «CAFÉ»
    are the same word here (grouping like `top_merchants`, plus accents)."""
    decomposed = unicodedata.normalize("NFKD", text.casefold())
    bare = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return " ".join(bare.split())


def is_purchase(row: MovementRowView) -> bool:
    return row.type == "expense" and row.subscription_id is None and row.source_type != "debt"


def nearest_rank(values: Sequence[int], fraction: float) -> int:
    """The nearest-rank percentile: always one of the real amounts, never an
    interpolation between two purchases that did not happen."""
    ordered = sorted(values)
    rank = max(1, math.ceil(fraction * len(ordered)))
    return ordered[rank - 1]


def small_threshold(window: Sequence[MovementRowView], currency: str) -> int | None:
    """The user's own "small", or `None` when it cannot be measured (too few
    purchases, or a currency without a band)."""
    bounds = threshold_bounds(currency)
    if bounds is None:
        return None
    amounts = [row.amount for row in window if is_purchase(row)]
    if len(amounts) < MIN_SAMPLE:
        return None
    floor, ceiling = bounds
    return min(max(round_to_nice_down(nearest_rank(amounts, SMALL_PERCENTILE)), floor), ceiling)


def small_purchases(
    rows: Sequence[MovementRowView], threshold: int | None
) -> tuple[MovementRowView, ...]:
    if threshold is None:
        return ()
    return tuple(row for row in rows if is_purchase(row) and row.amount <= threshold)


@dataclass(frozen=True)
class SmallGroup:
    category_id: str | None
    """`None` is the unclassified bucket — unless `is_rest`, where it means «Otros»."""
    count: int
    total: int
    is_rest: bool = False


@dataclass(frozen=True)
class RepeatedLabel:
    label: str
    """The spelling the user typed last, as `top_merchants` does."""
    count: int
    total: int


@dataclass(frozen=True)
class SmallPurchasesStory:
    threshold: int
    count: int
    total: int
    days_equiv: int
    groups: tuple[SmallGroup, ...]
    top_repeated: RepeatedLabel | None


def group_by_category(small: Sequence[MovementRowView]) -> tuple[SmallGroup, ...]:
    """By category, most purchases first; past `MAX_GROUPS` the tail folds into one
    «Otros» group so the legend never outgrows the dots."""
    counts: Counter[str | None] = Counter()
    totals: Counter[str | None] = Counter()
    for row in small:
        counts[row.category_id] += 1
        totals[row.category_id] += row.amount
    ranked = sorted(counts, key=lambda cid: (-counts[cid], -totals[cid], cid or ""))
    groups = [SmallGroup(category_id=cid, count=counts[cid], total=totals[cid]) for cid in ranked]
    if len(groups) <= MAX_GROUPS:
        return tuple(groups)
    head, tail = groups[: MAX_GROUPS - 1], groups[MAX_GROUPS - 1 :]
    rest = SmallGroup(
        category_id=None,
        count=sum(g.count for g in tail),
        total=sum(g.total for g in tail),
        is_rest=True,
    )
    return (*head, rest)


def top_repeated(
    small: Sequence[MovementRowView], category_names: Mapping[str, str]
) -> RepeatedLabel | None:
    """«La que más repetiste»: the description repeated most among the small
    purchases. Only when it repeats `MIN_REPEATS` times or more, and only when it is
    not just the category's name again («Café» inside Café says nothing new)."""
    by_label: dict[str, list[MovementRowView]] = {}
    for row in small:
        key = fold_text(row.description)
        if key:
            by_label.setdefault(key, []).append(row)
    if not by_label:
        return None
    key, rows = min(
        by_label.items(),
        key=lambda item: (-len(item[1]), -sum(r.amount for r in item[1]), item[0]),
    )
    if len(rows) < MIN_REPEATS:
        return None
    categories = Counter(r.category_id for r in rows if r.category_id is not None)
    if categories:
        category_id = min(categories, key=lambda cid: (-categories[cid], cid))
        if fold_text(category_names.get(category_id, "")) == key:
            return None
    latest = max(rows, key=lambda r: r.occurred_on)
    return RepeatedLabel(
        label=latest.description.strip(),
        count=len(rows),
        total=sum(r.amount for r in rows),
    )


def small_purchases_story(
    month_rows: Sequence[MovementRowView],
    *,
    threshold: int | None,
    month_expense: int,
    days_in_month: int,
    category_names: Mapping[str, str],
) -> SmallPurchasesStory | None:
    """The story plays only when it is worth telling: at least `MIN_SMALL_COUNT`
    small purchases that add up to `MIN_SHARE_OF_MONTH` of the month or more."""
    if threshold is None or month_expense <= 0:
        return None
    small = small_purchases(month_rows, threshold)
    total = sum(row.amount for row in small)
    if len(small) < MIN_SMALL_COUNT or total < MIN_SHARE_OF_MONTH * month_expense:
        return None
    per_day = month_expense / days_in_month
    return SmallPurchasesStory(
        threshold=threshold,
        count=len(small),
        total=total,
        days_equiv=round_half_up(total / per_day),
        groups=group_by_category(small),
        top_repeated=top_repeated(small, category_names),
    )


def round_half_up(value: float) -> int:
    """Python's `round` is banker's (2.5 → 2); a person expects 3."""
    return math.floor(value + 0.5)
