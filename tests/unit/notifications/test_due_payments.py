"""Which payments a reminder mentions on a given day."""

from datetime import date

import pytest

from src.modules.notifications.domain.due_payments import (
    due_items,
    loan_pays_on,
    notice_days,
    whole_units,
)

from .fakes import loan, schedule

TODAY = date(2026, 12, 16)


def _days(items: list) -> list[tuple[str, int]]:  # type: ignore[type-arg]
    return [(item.name, item.days_ahead) for item in items]


@pytest.mark.parametrize(
    ("remind", "expected"),
    [
        ("same_day", (0,)),
        ("day_before", (0, 1)),
        ("three_days", (0, 3)),
        ("week_before", (0, 7)),
        ("none", (0,)),
    ],
)
def test_a_payment_is_mentioned_on_its_day_and_as_far_ahead_as_it_asked(
    remind: str, expected: tuple[int, ...]
) -> None:
    assert notice_days(remind) == expected


@pytest.mark.parametrize(
    ("remind", "charge_on", "days_ahead"),
    [
        ("day_before", "2026-12-17", 1),
        ("three_days", "2026-12-19", 3),
        ("week_before", "2026-12-23", 7),
    ],
)
def test_a_subscription_is_announced_exactly_its_lead_ahead(
    remind: str, charge_on: str, days_ahead: int
) -> None:
    items = due_items(TODAY, [schedule(remind=remind, charge_dates=(charge_on,))], [], "COP")

    assert _days(items) == [("Netflix", days_ahead)]
    assert (items[0].amount, items[0].currency, items[0].kind) == (89_900, "COP", "subscription")


@pytest.mark.parametrize(
    ("remind", "charge_on"),
    [
        ("day_before", "2026-12-18"),
        ("day_before", "2026-12-19"),
        ("three_days", "2026-12-17"),
        ("week_before", "2026-12-17"),
        ("same_day", "2026-12-17"),
        ("none", "2026-12-17"),
    ],
)
def test_a_charge_on_any_other_day_is_not_mentioned(remind: str, charge_on: str) -> None:
    assert due_items(TODAY, [schedule(remind=remind, charge_dates=(charge_on,))], [], "COP") == []


@pytest.mark.parametrize("remind", ["same_day", "day_before", "three_days", "week_before", "none"])
def test_the_day_of_the_charge_is_mentioned_whatever_the_notice(remind: str) -> None:
    items = due_items(TODAY, [schedule(remind=remind, charge_dates=("2026-12-16",))], [], "COP")

    assert _days(items) == [("Netflix", 0)]


def test_a_weekly_charge_can_be_due_today_and_announced_for_next_week_at_once() -> None:
    weekly = schedule("Gym", remind="week_before", charge_dates=("2026-12-16", "2026-12-23"))

    assert _days(due_items(TODAY, [weekly], [], "COP")) == [("Gym", 0), ("Gym", 7)]


@pytest.mark.parametrize(
    ("remind", "pay_day", "days_ahead"),
    [
        ("same_day", 16, 0),
        ("none", 16, 0),
        ("day_before", 16, 0),
        ("day_before", 17, 1),
        ("three_days", 19, 3),
        ("week_before", 23, 7),
    ],
)
def test_a_loan_follows_the_same_leads_from_its_pay_day(
    remind: str, pay_day: int, days_ahead: int
) -> None:
    items = due_items(TODAY, [], [loan(remind=remind, pay_day=pay_day)], "COP")

    assert _days(items) == [("Hipoteca", days_ahead)]
    assert items[0].kind == "loan"


def test_a_loan_is_not_mentioned_between_its_notice_and_its_day() -> None:
    assert due_items(TODAY, [], [loan(remind="three_days", pay_day=18)], "COP") == []


def test_a_pay_day_past_the_end_of_the_month_falls_on_its_last_day() -> None:
    """Paid on the 31st means the 30th in November and the 28th in February."""
    assert loan_pays_on(31, date(2026, 11, 30))
    assert not loan_pays_on(31, date(2026, 11, 29))
    assert loan_pays_on(31, date(2027, 2, 28))
    assert loan_pays_on(30, date(2028, 2, 29))
    assert loan_pays_on(31, date(2026, 12, 31))
    assert not loan_pays_on(31, date(2026, 12, 30))

    day_before = due_items(date(2026, 11, 29), [], [loan(pay_day=31)], "COP")
    assert _days(day_before) == [("Hipoteca", 1)]


def test_the_lead_crosses_into_next_month() -> None:
    items = due_items(date(2026, 12, 29), [], [loan(pay_day=5, remind="week_before")], "COP")

    assert _days(items) == [("Hipoteca", 7)]


@pytest.mark.parametrize("balance", [0, -1.5])
def test_a_loan_that_is_paid_off_is_never_mentioned(balance: float) -> None:
    assert due_items(TODAY, [], [loan(pay_day=16, balance=balance)], "COP") == []


def test_a_loan_amount_is_rounded_to_whole_currency_units() -> None:
    assert whole_units(1_720_720.4, "COP") == 1_720_720
    assert whole_units(1_720_720.5, "COP") == 1_720_721
    # In a currency with cents the minor units are rounded to a whole dollar.
    assert whole_units(152_349.7, "USD") == 152_300
    assert whole_units(152_350.0, "USD") == 152_400

    items = due_items(TODAY, [], [loan(pay_day=16)], "COP")
    assert (items[0].amount, items[0].currency) == (1_720_720, "COP")


def test_what_is_due_soonest_comes_first() -> None:
    items = due_items(
        TODAY,
        [
            schedule("Dominio", remind="week_before", charge_dates=("2026-12-23",)),
            schedule("Netflix", charge_dates=("2026-12-17",)),
            schedule("Spotify", remind="none", charge_dates=("2026-12-16",)),
        ],
        [loan(remind="three_days", pay_day=19)],
        "COP",
    )

    assert _days(items) == [("Spotify", 0), ("Netflix", 1), ("Hipoteca", 3), ("Dominio", 7)]
