"""Averages the stories compare against — each one the honest kind.

- **Per weekday**: what an average Saturday costs, i.e. the month's Saturday spend
  divided by how many Saturdays the month had. A total would crown whichever weekday
  happened to appear five times.
- **Per category, three months**: the mean over the months the user actually tracked
  (a month before they started is not a month they spent zero in).
- **The normal week**: the mean of the last eight ISO weeks that had spending.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date

from src.modules.assistant.application.ports.movements_reader import (
    DaySpendView,
    PeriodSummaryView,
)
from src.modules.assistant.application.services.small_purchases import round_half_up
from src.modules.assistant.domain.periods import (
    days_in_month,
    week_label,
    weekday_index,
    weekday_occurrences,
)


def daily_series(days: Sequence[DaySpendView], period: str) -> tuple[int, ...]:
    """The month day by day, zeros included: index 0 is the 1st. Raw on purpose —
    the client smooths the line, the payload keeps the truth."""
    series = [0] * days_in_month(period)
    for day in days:
        if day.day.startswith(period):
            series[int(day.day[8:10]) - 1] += day.spent
    return tuple(series)


def weekday_totals(days: Sequence[DaySpendView]) -> tuple[int, ...]:
    totals = [0] * 7
    for day in days:
        totals[weekday_index(day.day)] += day.spent
    return tuple(totals)


def weekday_averages(days: Sequence[DaySpendView], period: str) -> tuple[int, ...]:
    """Monday first: each weekday's spend divided by its occurrences in the month."""
    totals = weekday_totals(days)
    occurrences = weekday_occurrences(period)
    return tuple(round_half_up(totals[i] / occurrences[i]) for i in range(7))


@dataclass(frozen=True)
class WeekdayExtremes:
    top_day: int
    low_day: int
    ratio: float | None
    """How many low days fit in a top day; `None` when the low day costs nothing
    (dividing by zero is not a comparison)."""


def weekday_extremes(averages: Sequence[int]) -> WeekdayExtremes:
    """Ties go to the earlier weekday, so the same month always crowns the same day."""
    top = max(range(7), key=lambda i: (averages[i], -i))
    low = min(range(7), key=lambda i: (averages[i], i))
    ratio = round(averages[top] / averages[low], 2) if averages[low] > 0 else None
    return WeekdayExtremes(top_day=top, low_day=low, ratio=ratio)


def weekend_share(days: Sequence[DaySpendView], expense_total: int) -> float | None:
    """Saturday + Sunday over the month's expense, 0..1."""
    if expense_total <= 0:
        return None
    totals = weekday_totals(days)
    return (totals[5] + totals[6]) / expense_total


def tracked(months: Sequence[PeriodSummaryView]) -> tuple[PeriodSummaryView, ...]:
    """The months the user was actually there — any movement at all."""
    return tuple(m for m in months if m.count > 0)


def expense_baseline(previous_months: Sequence[PeriodSummaryView]) -> int | None:
    """Mean monthly expense over the tracked previous months; `None` without history."""
    history = tracked(previous_months)
    if not history:
        return None
    return round_half_up(sum(m.expense_total for m in history) / len(history))


def category_baselines(previous_months: Sequence[PeriodSummaryView]) -> Mapping[str, int]:
    """Per category, the mean over the tracked previous months — a month where the
    category was absent counts as zero, a month before the user started does not count."""
    history = tracked(previous_months)
    if not history:
        return {}
    sums: dict[str, int] = {}
    for month in history:
        for row in month.by_category:
            if row.category_id is not None:
                sums[row.category_id] = sums.get(row.category_id, 0) + row.spent
    return {cid: round_half_up(total / len(history)) for cid, total in sums.items()}


def normal_week(days: Sequence[DaySpendView]) -> int | None:
    """Mean of the weekly totals of the ISO weeks in `days` that had spending —
    `days` is the eight weeks before the one under review. `None` without any."""
    weeks: dict[str, int] = {}
    for day in days:
        label = week_label(date.fromisoformat(day.day))
        weeks[label] = weeks.get(label, 0) + day.spent
    spent = [total for total in weeks.values() if total > 0]
    if not spent:
        return None
    return round_half_up(sum(spent) / len(spent))


def delta(current: int, baseline: int | None) -> float | None:
    """Signed change as a fraction (-0.12 = 12 % less), rounded to 4 decimals;
    `None` when there is nothing honest to compare against."""
    if baseline is None or baseline <= 0:
        return None
    return round((current - baseline) / baseline, 4)
