"""What day and hour it is for a person, from the IANA zone on their account."""

from datetime import UTC, date, datetime

import pytest

from src.shared.adapters.inbound.http.today import resolve_today
from src.shared.domain.errors import ValidationError
from src.shared.domain.timezones import (
    DEFAULT_TIMEZONE,
    is_valid_timezone,
    local_now,
    local_today,
)


@pytest.mark.parametrize(
    "name", ["America/Bogota", "Europe/Madrid", "Pacific/Honolulu", "Asia/Kolkata", "UTC"]
)
def test_real_zones_are_valid(name: str) -> None:
    assert is_valid_timezone(name)


@pytest.mark.parametrize(
    "name",
    [
        "",
        "Bogota",
        "America/Bogotá",
        "america/bogota",
        "GMT-5",
        "-05:00",
        "America",
        "../etc/passwd",
    ],
)
def test_anything_else_is_not(name: str) -> None:
    assert not is_valid_timezone(name)


def test_the_default_is_bogota() -> None:
    assert DEFAULT_TIMEZONE == "America/Bogota"


@pytest.mark.parametrize(
    ("zone", "expected"),
    [
        # 03:30 UTC on Jan 1st: still New Year's Eve in the Americas and Hawaii.
        ("America/Bogota", date(2025, 12, 31)),
        ("Pacific/Honolulu", date(2025, 12, 31)),
        ("Europe/Madrid", date(2026, 1, 1)),
        ("Asia/Tokyo", date(2026, 1, 1)),
        ("UTC", date(2026, 1, 1)),
    ],
)
def test_today_depends_on_where_the_person_is(zone: str, expected: date) -> None:
    assert local_today(datetime(2026, 1, 1, 3, 30, tzinfo=UTC), zone) == expected


def test_daylight_saving_moves_the_local_hour_not_the_rule() -> None:
    # Madrid is UTC+1 in winter and UTC+2 in summer.
    assert local_now(datetime(2026, 1, 15, 7, 0, tzinfo=UTC), "Europe/Madrid").hour == 8
    assert local_now(datetime(2026, 7, 15, 7, 0, tzinfo=UTC), "Europe/Madrid").hour == 9
    # The night the clocks go forward (Mar 29, 2026) 02:00 does not exist there.
    assert local_now(datetime(2026, 3, 29, 0, 59, tzinfo=UTC), "Europe/Madrid").hour == 1
    assert local_now(datetime(2026, 3, 29, 1, 0, tzinfo=UTC), "Europe/Madrid").hour == 3


@pytest.mark.parametrize("zone", [None, "", "Not/AZone"])
def test_an_absent_or_unknown_zone_reads_as_the_default(zone: str | None) -> None:
    now = datetime(2026, 1, 1, 3, 30, tzinfo=UTC)
    assert local_now(now, zone) == local_now(now, DEFAULT_TIMEZONE)
    assert local_now(now, zone).hour == 22


def test_a_naive_instant_is_taken_as_utc() -> None:
    assert local_now(datetime(2026, 1, 1, 3, 30), "America/Bogota").hour == 22


# --- the endpoints' "today" ---


def test_the_clients_today_wins_over_the_zone() -> None:
    assert resolve_today("2020-02-29", "Pacific/Honolulu") == "2020-02-29"


def test_without_it_today_is_the_callers_local_day() -> None:
    # UTC+14 and UTC-11 are never on the same calendar day, whenever this runs.
    ahead = resolve_today(None, "Pacific/Kiritimati")
    behind = resolve_today(None, "Pacific/Pago_Pago")
    assert ahead > behind


def test_a_malformed_today_is_still_refused() -> None:
    with pytest.raises(ValidationError):
        resolve_today("31/12/2026", "America/Bogota")
