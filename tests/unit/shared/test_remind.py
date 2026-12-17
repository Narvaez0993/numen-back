import pytest

from src.shared.domain.money import format_money
from src.shared.domain.remind import DEFAULT_REMIND, LEAD_DAYS, as_remind


@pytest.mark.parametrize("stored", ["same_day", "day_before", "three_days", "week_before", "none"])
def test_a_known_notice_is_read_back_as_it_was_stored(stored: str) -> None:
    assert as_remind(stored) == stored


@pytest.mark.parametrize("stored", ["", "two_days", "NONE"])
def test_anything_else_reads_as_the_default(stored: str) -> None:
    assert as_remind(stored) == DEFAULT_REMIND == "day_before"


def test_each_notice_has_its_lead_and_none_has_no_advance_at_all() -> None:
    assert LEAD_DAYS == {"same_day": 0, "day_before": 1, "three_days": 3, "week_before": 7}


@pytest.mark.parametrize(
    ("amount", "currency", "lang", "expected"),
    [
        (89_900, "COP", "es", "$89.900"),
        (89_900, "COP", "en", "$89,900"),
        (1_599, "USD", "en", "$15.99"),
        (1_500, "USD", "es", "$15"),
        (1_234_550, "EUR", "es", "€12.345,50"),
    ],
)
def test_money_is_written_the_way_each_language_reads_it(
    amount: int, currency: str, lang: str, expected: str
) -> None:
    assert format_money(amount, currency, lang) == expected
