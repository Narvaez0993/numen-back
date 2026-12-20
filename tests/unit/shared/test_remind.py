import pytest

from src.shared.domain.remind import DEFAULT_REMIND, LEAD_DAYS, as_remind


@pytest.mark.parametrize("stored", ["same_day", "day_before", "three_days", "week_before", "none"])
def test_a_known_notice_is_read_back_as_it_was_stored(stored: str) -> None:
    assert as_remind(stored) == stored


@pytest.mark.parametrize("stored", ["", "two_days", "NONE"])
def test_anything_else_reads_as_the_default(stored: str) -> None:
    assert as_remind(stored) == DEFAULT_REMIND == "day_before"


def test_each_notice_has_its_lead_and_none_has_no_advance_at_all() -> None:
    assert LEAD_DAYS == {"same_day": 0, "day_before": 1, "three_days": 3, "week_before": 7}
