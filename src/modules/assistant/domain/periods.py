"""Period arithmetic for the proactive jobs — the ONLY place it lives.

Months are `YYYY-MM`; weeks are ISO (`2026-W31`, Monday through Sunday). The
weekly job runs on Mondays and reviews the week just finished: the ISO week
containing `today - 7 days`.
"""

from datetime import date, timedelta


def previous_month(today: str) -> str:
    day = date.fromisoformat(today)
    year, month = (day.year, day.month - 1) if day.month > 1 else (day.year - 1, 12)
    return f"{year:04d}-{month:02d}"


def month_bounds(period: str) -> tuple[str, str]:
    first = date.fromisoformat(f"{period}-01")
    if first.month == 12:
        next_first = first.replace(year=first.year + 1, month=1)
    else:
        next_first = first.replace(month=first.month + 1)
    return first.isoformat(), (next_first - timedelta(days=1)).isoformat()


def week_label(day: date) -> str:
    year, week, _ = day.isocalendar()
    return f"{year:04d}-W{week:02d}"


def previous_iso_week(today: str) -> str:
    """The full ISO week that just ended — the one containing `today - 7d`."""
    return week_label(date.fromisoformat(today) - timedelta(days=7))


def iso_week_bounds(period: str) -> tuple[str, str]:
    year, week = int(period[:4]), int(period.split("W")[1])
    monday = date.fromisocalendar(year, week, 1)
    return monday.isoformat(), (monday + timedelta(days=6)).isoformat()


def previous_iso_week_label(period: str) -> str:
    monday, _ = iso_week_bounds(period)
    return week_label(date.fromisoformat(monday) - timedelta(days=7))


def round_to_nice(amount: int) -> int:
    """Up to a round figure a human would set as a cap ($287.450 → $290.000)."""
    if amount <= 0:
        return 0
    digits = len(str(amount))
    step: int = 10 ** max(0, digits - 2)
    return ((amount + step - 1) // step) * step


def round_to_nice_down(amount: int) -> int:
    """Down — a treat suggestion never overshoots what actually fits."""
    if amount <= 0:
        return 0
    digits = len(str(amount))
    step: int = 10 ** max(0, digits - 2)
    return (amount // step) * step


def shift_month(period: str, months: int) -> str:
    """`YYYY-MM` moved by `months` (negative goes back): `2026-01`, -1 → `2025-12`."""
    year, month = int(period[:4]), int(period[5:7])
    index = year * 12 + (month - 1) + months
    return f"{index // 12:04d}-{index % 12 + 1:02d}"


def days_in_month(period: str) -> int:
    _, last = month_bounds(period)
    return date.fromisoformat(last).day


def weekday_index(day: str) -> int:
    """0 = Monday … 6 = Sunday — the order every story's `number[7]` uses."""
    return date.fromisoformat(day).weekday()


def weekday_occurrences(period: str) -> tuple[int, ...]:
    """How many Mondays, Tuesdays… a month has (4 or 5 each), Monday first."""
    counts = [0] * 7
    first, last = month_bounds(period)
    day = date.fromisoformat(first)
    end = date.fromisoformat(last)
    while day <= end:
        counts[day.weekday()] += 1
        day += timedelta(days=1)
    return tuple(counts)


def month_slices(date_from: str, date_to: str) -> tuple[tuple[str, str], ...]:
    """A date range cut at calendar-month boundaries, oldest first — so a reader
    capped per call (the movements listing stops at 1000) is asked month by month."""
    start, end = date.fromisoformat(date_from), date.fromisoformat(date_to)
    slices: list[tuple[str, str]] = []
    while start <= end:
        _, month_last = month_bounds(start.isoformat()[:7])
        stop = min(end, date.fromisoformat(month_last))
        slices.append((start.isoformat(), stop.isoformat()))
        start = stop + timedelta(days=1)
    return tuple(slices)


def add_days(day: str, days: int) -> str:
    return (date.fromisoformat(day) + timedelta(days=days)).isoformat()


def days_between(date_from: str, date_to: str) -> int:
    """Calendar days from one date to the other, both counted (same day → 1)."""
    return (date.fromisoformat(date_to) - date.fromisoformat(date_from)).days + 1
