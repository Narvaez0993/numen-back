"""The day a cap runs out at the month's pace.

The rate is `spent / days_elapsed`, the money left lasts `floor(remaining / rate)` more
days, and a date only exists when it is a fact worth saying: not in the first days, not
with nothing spent, not once the cap is already gone, and not when the money outlives
the month.
"""

from datetime import date

import pytest

from src.modules.budgets.domain.spending_cap import progress, runs_out_on

DEC_8 = date(2026, 12, 8)


def december(*, target: int, spent: int, day: int):
    return progress(
        target=target,
        spent=spent,
        days_left=31 - day + 1,
        days_elapsed=day,
        total_days=31,
        today=date(2026, 12, day),
    )


def test_dec_8_210k_spent_90k_left_runs_out_on_the_11th() -> None:
    """The worked example: rate 26.250 a day, 90.000 lasts 3.43 of them -> 3 whole days."""
    cap = december(target=300_000, spent=210_000, day=8)

    assert cap.remaining == 90_000
    assert cap.runs_out_on == date(2026, 12, 11)


def test_the_function_and_the_progress_agree() -> None:
    assert runs_out_on(
        spent=210_000, remaining=90_000, days_elapsed=8, total_days=31, today=DEC_8
    ) == date(2026, 12, 11)


def test_the_days_are_whole_days_never_rounded_up() -> None:
    """3.43 days is the 3rd day, not the 4th: on the 4th it is already gone."""
    assert december(target=300_000, spent=210_000, day=8).runs_out_on != date(2026, 12, 12)


def test_the_cap_that_lasts_the_month_has_no_date() -> None:
    cap = december(target=3_000_000, spent=210_000, day=8)

    assert cap.runs_out_on is None


def test_the_last_day_of_the_month_still_counts() -> None:
    """Spent 200.000 in 10 days leaves 100.000 on a 300.000 cap: 5 more days, the 15th."""
    assert december(target=300_000, spent=200_000, day=10).runs_out_on == date(2026, 12, 15)
    # Exactly on the 31st (21 days after the 10th) is inside the month...
    edge = runs_out_on(
        spent=100_000, remaining=210_000, days_elapsed=10, total_days=31, today=date(2026, 12, 10)
    )
    assert edge == date(2026, 12, 31)
    # ...and one more peso of remaining that buys a 22nd day is past it.
    past = runs_out_on(
        spent=100_000, remaining=220_000, days_elapsed=10, total_days=31, today=date(2026, 12, 10)
    )
    assert past is None


@pytest.mark.parametrize("day", [1, 2])
def test_too_young_a_month_says_nothing(day: int) -> None:
    """Under MIN_DAYS_FOR_PROJECTION one dinner would announce the cap's death."""
    assert december(target=100_000, spent=90_000, day=day).runs_out_on is None


def test_the_third_day_is_the_first_with_a_date() -> None:
    assert december(target=100_000, spent=60_000, day=3).runs_out_on == date(2026, 12, 5)


def test_nothing_spent_has_no_rate() -> None:
    assert december(target=100_000, spent=0, day=15).runs_out_on is None


def test_a_cap_already_spent_has_no_date() -> None:
    assert december(target=100_000, spent=100_000, day=15).runs_out_on is None
    assert december(target=100_000, spent=130_000, day=15).runs_out_on is None


def test_without_today_the_date_stays_unnamed() -> None:
    """Callers that never show the date keep calling `progress` as before."""
    cap = progress(target=300_000, spent=210_000, days_left=24, days_elapsed=8, total_days=31)

    assert cap.runs_out_on is None
