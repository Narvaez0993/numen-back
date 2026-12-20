"""When the hourly sweeps compose for a person: at 1:00 a.m. on their own 1st and at
2:00 a.m. on their own Monday — the hours Bogotá always got — wherever they live."""

from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest

from src.modules.assistant.application.ports.users_reader import UserView
from src.modules.assistant.application.services.sweep_schedule import (
    MONTHLY_HOUR,
    WEEKLY_HOUR,
    WINDOW_HOURS,
    monthly_period_due,
    weekly_period_due,
)
from src.modules.assistant.application.use_cases.run_monthly_summaries import (
    RunMonthlySummariesUseCase,
)
from src.modules.assistant.application.use_cases.run_weekly_reviews import (
    RunWeeklyReviewsUseCase,
)

BOGOTA = "America/Bogota"
MADRID = "Europe/Madrid"
HONOLULU = "Pacific/Honolulu"


def utc(*parts: int) -> datetime:
    return datetime(*parts, tzinfo=UTC)  # type: ignore[arg-type]


# --- monthly ---


def test_bogota_still_gets_the_corte_at_six_utc_on_the_first() -> None:
    assert (MONTHLY_HOUR, WEEKLY_HOUR) == (1, 2)
    assert monthly_period_due(utc(2026, 8, 1, 5), BOGOTA) is None  # midnight there
    assert monthly_period_due(utc(2026, 8, 1, 6), BOGOTA) == "2026-07"  # 1:00 a.m.


def test_the_hourly_run_only_answers_in_the_window_after_the_trigger() -> None:
    due = [
        hour
        for hour in range(24)
        if monthly_period_due(utc(2026, 8, 1, 0) + timedelta(hours=5 + hour), BOGOTA)
    ]
    assert due == list(range(MONTHLY_HOUR, MONTHLY_HOUR + WINDOW_HOURS))
    assert monthly_period_due(utc(2026, 8, 15, 6), BOGOTA) is None  # any other day


@pytest.mark.parametrize(
    ("zone", "first_due_utc"),
    [
        (MADRID, utc(2026, 7, 31, 23)),  # UTC+2 in summer: 1:00 a.m. Aug 1
        (BOGOTA, utc(2026, 8, 1, 6)),
        (HONOLULU, utc(2026, 8, 1, 11)),  # UTC-10
        ("Pacific/Kiritimati", utc(2026, 7, 31, 11)),  # UTC+14
    ],
)
def test_each_zone_closes_july_at_its_own_instant(zone: str, first_due_utc: datetime) -> None:
    assert monthly_period_due(first_due_utc - timedelta(hours=1), zone) is None
    assert monthly_period_due(first_due_utc, zone) == "2026-07"


def test_over_two_days_of_hourly_runs_every_zone_is_due_for_the_same_month_only() -> None:
    start = utc(2026, 7, 31, 0)
    for zone in (MADRID, BOGOTA, HONOLULU, "Pacific/Kiritimati", "Asia/Kolkata"):
        periods = [monthly_period_due(start + timedelta(hours=h), zone) for h in range(72)]
        assert [p for p in periods if p] == ["2026-07"] * WINDOW_HOURS, zone


def test_madrid_in_winter_and_summer_is_due_at_one_local_either_way() -> None:
    assert monthly_period_due(utc(2026, 2, 1, 0), MADRID) == "2026-01"  # UTC+1
    assert monthly_period_due(utc(2026, 1, 31, 23), MADRID) is None
    assert monthly_period_due(utc(2026, 7, 31, 23), MADRID) == "2026-07"
    assert monthly_period_due(utc(2026, 7, 31, 22), MADRID) is None


def test_a_zone_that_skips_one_oclock_on_the_first_is_still_served_that_morning() -> None:
    """Asunción moved its clocks forward at midnight on Sunday Oct 1, 2023 — the 1st
    went 23:59 → 01:00, so its first hours are 1, 2, 3 and the window still holds
    three runs."""
    zone = "America/Asuncion"
    hits = [monthly_period_due(utc(2023, 10, 1, 0) + timedelta(hours=h), zone) for h in range(24)]
    assert [p for p in hits if p] == ["2023-09"] * WINDOW_HOURS


def test_catch_up_takes_anyone_past_their_trigger() -> None:
    assert monthly_period_due(utc(2026, 8, 15, 18), BOGOTA, catch_up=True) == "2026-07"
    assert monthly_period_due(utc(2026, 8, 1, 20), BOGOTA, catch_up=True) == "2026-07"
    # …but never before it: 00:30 on the 1st in Bogotá.
    assert monthly_period_due(utc(2026, 8, 1, 5, 30), BOGOTA, catch_up=True) is None
    # On the 31st the month under catch-up is still the one before.
    assert monthly_period_due(utc(2026, 7, 31, 18), BOGOTA, catch_up=True) == "2026-06"


# --- weekly ---


def test_bogota_still_gets_the_review_at_seven_utc_on_monday() -> None:
    # Monday Aug 3, 2026.
    assert weekly_period_due(utc(2026, 8, 3, 6), BOGOTA) is None
    assert weekly_period_due(utc(2026, 8, 3, 7), BOGOTA) == "2026-W31"
    assert weekly_period_due(utc(2026, 8, 4, 7), BOGOTA) is None


@pytest.mark.parametrize(
    ("zone", "first_due_utc"),
    [
        (MADRID, utc(2026, 8, 3, 0)),
        (HONOLULU, utc(2026, 8, 3, 12)),
        ("Asia/Tokyo", utc(2026, 8, 2, 17)),
    ],
)
def test_monday_starts_at_a_different_instant_in_each_zone(
    zone: str, first_due_utc: datetime
) -> None:
    assert weekly_period_due(first_due_utc - timedelta(hours=1), zone) is None
    assert weekly_period_due(first_due_utc, zone) == "2026-W31"


def test_the_week_after_the_clocks_change_is_due_at_two_local_all_the_same() -> None:
    # Madrid went to summer time on Sunday Mar 29, 2026; Monday the 30th is UTC+2.
    assert weekly_period_due(utc(2026, 3, 30, 0), MADRID) == "2026-W13"
    assert weekly_period_due(utc(2026, 3, 29, 23), MADRID) is None
    # The Monday before, UTC+1.
    assert weekly_period_due(utc(2026, 3, 23, 1), MADRID) == "2026-W12"
    assert weekly_period_due(utc(2026, 3, 23, 0), MADRID) is None


def test_weekly_catch_up() -> None:
    assert weekly_period_due(utc(2026, 8, 6, 15), BOGOTA, catch_up=True) == "2026-W31"
    assert weekly_period_due(utc(2026, 8, 3, 6), BOGOTA, catch_up=True) is None  # 1 a.m. Monday
    assert weekly_period_due(utc(2026, 8, 2, 15), BOGOTA, catch_up=True) == "2026-W30"


# --- the sweeps ---


def person(zone: str, tier: str = "free") -> UserView:
    return UserView(
        user_id=uuid4(), tier=tier, language="es", currency="COP", objective=None, timezone=zone
    )


class Reader:
    def __init__(self, *users: UserView) -> None:
        self.users = users

    async def list_users(self, tier: str | None = None) -> tuple[UserView, ...]:
        return self.users


class Clock:
    def __init__(self, now: datetime) -> None:
        self.current = now

    def now(self) -> datetime:
        return self.current


class OncePerPeriod:
    """Stands in for the composer AND its unique index: the second request for the
    same user and period is skipped, as the real one does."""

    def __init__(self) -> None:
        self.written: list[tuple[UUID, str]] = []

    async def execute(self, target: UserView, period: str) -> str | None:
        if (target.user_id, period) in self.written:
            return None
        self.written.append((target.user_id, period))
        return "out"


async def test_one_hourly_run_composes_only_for_those_whose_month_just_closed() -> None:
    bogota, madrid, honolulu = person(BOGOTA), person(MADRID), person(HONOLULU)
    compose = OncePerPeriod()
    clock = Clock(utc(2026, 8, 1, 6))
    sweep = RunMonthlySummariesUseCase(
        users_reader=Reader(bogota, madrid, honolulu),
        compose=compose,  # type: ignore[arg-type]
        clock=clock,
    )

    counts = await sweep.execute()

    assert counts == {"generated": 1, "skipped": 0, "failed": 0}
    assert compose.written == [(bogota.user_id, "2026-07")]


async def test_three_days_of_hourly_runs_give_everyone_one_corte_each() -> None:
    people = [person(BOGOTA), person(MADRID), person(HONOLULU), person("Pacific/Kiritimati")]
    compose = OncePerPeriod()
    clock = Clock(utc(2026, 7, 30, 0))
    sweep = RunMonthlySummariesUseCase(
        users_reader=Reader(*people),
        compose=compose,  # type: ignore[arg-type]
        clock=clock,
    )

    generated = 0
    for _ in range(96):
        generated += (await sweep.execute())["generated"]
        clock.current += timedelta(hours=1)

    assert generated == len(people)
    assert sorted(compose.written) == sorted((p.user_id, "2026-07") for p in people)


async def test_the_catch_up_run_backfills_and_a_second_one_writes_nothing() -> None:
    people = [person(BOGOTA), person(MADRID), person(HONOLULU)]
    compose = OncePerPeriod()
    sweep = RunMonthlySummariesUseCase(
        users_reader=Reader(*people),
        compose=compose,  # type: ignore[arg-type]
        clock=Clock(utc(2026, 8, 9, 14)),
    )

    assert (await sweep.execute())["generated"] == 0  # the hourly run: nobody's hour
    assert (await sweep.execute(catch_up=True))["generated"] == 3
    assert await sweep.execute(catch_up=True) == {"generated": 0, "skipped": 3, "failed": 0}


async def test_a_week_of_hourly_runs_gives_everyone_one_review_each() -> None:
    people = [person(BOGOTA), person(MADRID), person(HONOLULU), person("Asia/Tokyo")]
    compose = OncePerPeriod()
    clock = Clock(utc(2026, 8, 1, 0))  # Saturday
    sweep = RunWeeklyReviewsUseCase(
        users_reader=Reader(*people),
        compose=compose,  # type: ignore[arg-type]
        clock=clock,
        audience="all",
    )

    for _ in range(24 * 5):
        await sweep.execute()
        clock.current += timedelta(hours=1)

    assert sorted(compose.written) == sorted((p.user_id, "2026-W31") for p in people)
