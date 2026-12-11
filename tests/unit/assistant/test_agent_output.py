"""The AgentOutput aggregate: play transitions, idempotent add, the frozen v2
payloads, and the period arithmetic every proactive job leans on."""

from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from src.modules.assistant.adapters.outbound.persistence.mappers.agent_output_mapper import (
    _play_from,
    _play_to,
)
from src.modules.assistant.application.dto.plays import (
    PLAY_ADAPTER,
    params_of,
    play_dto_from_domain,
)
from src.modules.assistant.application.dto.slides import (
    MONTHLY_PAYLOAD_ADAPTER,
    WEEKLY_PAYLOAD_ADAPTER,
)
from src.modules.assistant.application.ports.agent_output_repository import (
    AgentOutputAlreadyExistsError,
)
from src.modules.assistant.domain.entities.agent_output import (
    PLAY_APPLIED,
    PLAY_APPLYING,
    PLAY_FAILED,
    PLAY_PROPOSED,
)
from src.modules.assistant.domain.periods import (
    iso_week_bounds,
    month_bounds,
    previous_iso_week,
    previous_iso_week_label,
    previous_month,
    round_to_nice,
    round_to_nice_down,
)
from tests.unit.assistant.fakes import USER_ID, FakeAgentOutputRepository, agent_output, play

AT = datetime(2026, 8, 2, 10, 0, 0, tzinfo=UTC)


# --- play transitions (the fake mirrors Mongo's conditional write) ---


async def test_claim_then_complete_play() -> None:
    repo = FakeAgentOutputRepository()
    output = agent_output()
    await repo.add(output)

    claimed = await repo.transition_play(
        USER_ID, output.id, "play-1", from_status=PLAY_PROPOSED, to_status=PLAY_APPLYING
    )
    assert claimed is not None
    assert claimed.play("play-1").status == PLAY_APPLYING  # type: ignore[union-attr]

    done = await repo.transition_play(
        USER_ID,
        output.id,
        "play-1",
        from_status=PLAY_APPLYING,
        to_status=PLAY_APPLIED,
        result_id="budget-9",
        applied_at=AT,
    )
    assert done is not None
    applied = done.play("play-1")
    assert applied is not None
    assert applied.status == PLAY_APPLIED
    assert applied.result_id == "budget-9"
    assert applied.applied_at == AT


async def test_double_claim_loses_the_race() -> None:
    repo = FakeAgentOutputRepository()
    output = agent_output()
    await repo.add(output)

    first = await repo.transition_play(
        USER_ID, output.id, "play-1", from_status=PLAY_PROPOSED, to_status=PLAY_APPLYING
    )
    second = await repo.transition_play(
        USER_ID, output.id, "play-1", from_status=PLAY_PROPOSED, to_status=PLAY_APPLYING
    )
    assert first is not None
    assert second is None


async def test_fail_records_the_code() -> None:
    repo = FakeAgentOutputRepository()
    output = agent_output(plays=(play(status=PLAY_APPLYING),))
    await repo.add(output)

    failed = await repo.transition_play(
        USER_ID,
        output.id,
        "play-1",
        from_status=PLAY_APPLYING,
        to_status=PLAY_FAILED,
        failure_code="plan_limit",
    )
    assert failed is not None
    landed = failed.play("play-1")
    assert landed is not None
    assert landed.status == PLAY_FAILED
    assert landed.failure_code == "plan_limit"


async def test_transition_unknown_play_returns_none() -> None:
    repo = FakeAgentOutputRepository()
    output = agent_output()
    await repo.add(output)

    moved = await repo.transition_play(
        USER_ID, output.id, "ghost", from_status=PLAY_PROPOSED, to_status=PLAY_APPLYING
    )
    assert moved is None


async def test_duplicate_period_raises_already_exists() -> None:
    repo = FakeAgentOutputRepository()
    await repo.add(agent_output())

    with pytest.raises(AgentOutputAlreadyExistsError):
        await repo.add(agent_output())


async def test_mark_read_writes_once() -> None:
    repo = FakeAgentOutputRepository()
    output = agent_output()
    await repo.add(output)

    first = await repo.mark_read(USER_ID, output.id, AT)
    later = datetime(2026, 8, 9, 10, 0, 0, tzinfo=UTC)
    second = await repo.mark_read(USER_ID, output.id, later)
    assert first is not None
    assert first.read_at == AT
    assert second is not None
    assert second.read_at == AT


def test_treat_is_not_applyable() -> None:
    advice = play(action="treat", params={"amount": 50_000})
    assert not advice.applyable
    assert play().applyable


# --- unions: frozen snapshots, extra=forbid ---


MONTHLY_SLIDES: list[dict] = [
    {
        "type": "month_line",
        "id": "month_line",
        "months": [
            {"period": "2026-06", "total": 1_200_000, "daily": [0] * 30, "avg_per_day": 40_000},
            {"period": "2026-07", "total": 1_310_000, "daily": [0] * 31, "avg_per_day": 42_258},
        ],
        "deltas": [{"period": "2026-06", "pct": 0.0917}],
        "text": "x",
    },
    {
        "type": "income_vs_spend",
        "id": "income_vs_spend",
        "income": 2_000_000,
        "expense": 1_310_000,
        "left": 690_000,
        "left_pct": 0.345,
        "previous_left_pct": None,
        "text": "x",
    },
    {
        "type": "categories",
        "id": "categories",
        "items": [
            {
                "category_id": "mercado",
                "name": "Mercado",
                "icon": "shopping-cart",
                "amount": 500_000,
                "avg_3m": 600_000,
                "delta_pct": -0.1667,
            }
        ],
        "text": "x",
    },
    {
        "type": "small_purchases",
        "id": "small_purchases",
        "threshold": 10_000,
        "count": 12,
        "total": 72_000,
        "days_equiv": 2,
        "groups": [{"name": "Café", "count": 12, "total": 72_000}],
        "top_repeated": {"label": "Tinto", "count": 12, "total": 72_000},
        "text": "x",
    },
    {
        "type": "weekdays",
        "id": "weekdays",
        "avg": [1, 2, 3, 4, 5, 6, 7],
        "top_day": 6,
        "low_day": 0,
        "ratio": 7.0,
        "text": "x",
    },
    {
        "type": "caps",
        "id": "caps",
        "items": [
            {
                "name": "Salidas",
                "scope": "pocket",
                "target": 250_000,
                "spent": 208_000,
                "held": True,
                "over_by": 0,
            }
        ],
        "text": "x",
    },
    {
        "type": "fixed_charges",
        "id": "fixed_charges",
        "monthly_total": 44_900,
        "yearly_total": 538_800,
        "pct_of_spend": 0.0343,
        "items": [{"name": "Netflix", "amount": 44_900, "is_new": False}],
        "text": "x",
    },
    {
        "type": "mode",
        "id": "mode",
        "key": "hormiga",
        "traits": [
            {"key": "small_count", "value": 47, "text": "47 compras pequeñas"},
            {"key": "saved_pct", "value": 0.19, "text": "Guardaste el 19 %"},
            {"key": "top_day", "value": 5, "text": "Sábados intensos"},
        ],
        "text": "x",
    },
    {
        "type": "next_month",
        "id": "next_month",
        "committed_total": 44_900,
        "items": [{"name": "Netflix", "amount": 44_900, "due_on": "2026-08-08"}],
        "play_id": "play-1",
        "text": "x",
    },
    {
        "type": "share",
        "id": "share",
        "mode_key": "hormiga",
        "headline_pct": -0.12,
        "top3": [{"name": "Mercado", "pct": 0.38}],
        "small_count": 12,
        "top_day": 5,
        "text": "x",
    },
]

WEEKLY_SLIDES: list[dict] = [
    {
        "type": "week_cover",
        "id": "week_cover",
        "total": 700_000,
        "normal": None,
        "delta_pct": None,
        "text": "x",
    },
    {
        "type": "week_days",
        "id": "week_days",
        "by_day": [52_000, 41_000, 298_000, 36_000, 74_000, 151_000, 48_000],
        "top_day": 2,
        "top_pct": 0.43,
        "top_movement": {"label": "Éxito", "amount": 268_000, "more": 2},
        "without_top": 432_000,
        "text": "x",
    },
    {
        "type": "week_categories",
        "id": "week_categories",
        "items": [
            {
                "category_id": None,
                "name": "Sin categoría",
                "icon": None,
                "amount": 1,
                "count": 1,
                "pct": 1.0,
            }
        ],
        "small_count": 0,
        "small_total": 0,
        "text": "x",
    },
    {
        "type": "week_caps",
        "id": "week_caps",
        "items": [
            {
                "name": "Mercado",
                "scope": "category",
                "target": 900_000,
                "spent": 298_000,
                "runs_out_on": None,
                "per_day": None,
                "one_off": True,
            }
        ],
        "text": "x",
    },
    {
        "type": "upcoming",
        "id": "upcoming",
        "items": [],
        "free_balance": 1_186_000,
        "per_day": 47_400,
        "until": "2026-12-31",
        "text": "x",
    },
    {
        "type": "week_play",
        "id": "week_play",
        "previous": {"text": "x", "status": "applied"},
        "play_id": None,
        "text": "x",
    },
]


def test_the_monthly_payload_round_trips_all_ten_stories() -> None:
    payload = {"version": 2, "slides": MONTHLY_SLIDES}
    parsed = MONTHLY_PAYLOAD_ADAPTER.validate_python(payload)
    assert [s.type for s in parsed.slides] == [s["type"] for s in MONTHLY_SLIDES]
    assert parsed.model_dump() == payload


def test_the_weekly_payload_round_trips_all_six_stories() -> None:
    payload = {"version": 2, "slides": WEEKLY_SLIDES}
    parsed = WEEKLY_PAYLOAD_ADAPTER.validate_python(payload)
    assert [s.type for s in parsed.slides] == [s["type"] for s in WEEKLY_SLIDES]
    assert parsed.model_dump() == payload


def test_payloads_reject_unknown_fields_and_the_wrong_kind() -> None:
    with pytest.raises(ValidationError):
        MONTHLY_PAYLOAD_ADAPTER.validate_python(
            {"version": 2, "slides": [{**MONTHLY_SLIDES[-1], "surprise": True}]}
        )
    with pytest.raises(ValidationError):  # a weekly story never lands in a Corte
        MONTHLY_PAYLOAD_ADAPTER.validate_python({"version": 2, "slides": WEEKLY_SLIDES[:1]})
    with pytest.raises(ValidationError):
        WEEKLY_PAYLOAD_ADAPTER.validate_python({"version": 2, "slides": MONTHLY_SLIDES[:1]})
    with pytest.raises(ValidationError):  # the v1 shape is gone
        MONTHLY_PAYLOAD_ADAPTER.validate_python(
            {"slides": [{"type": "cover", "id": "cover", "text": "x"}]}
        )


def test_payloads_enforce_the_contracts_shapes() -> None:
    bad_weekday = {**MONTHLY_SLIDES[4], "top_day": 7}
    two_traits = {**MONTHLY_SLIDES[7], "traits": MONTHLY_SLIDES[7]["traits"][:2]}
    unknown_mode = {**MONTHLY_SLIDES[7], "key": "derroche"}
    six_days = {**WEEKLY_SLIDES[1], "by_day": [0] * 6}
    for slide in (bad_weekday, two_traits, unknown_mode):
        with pytest.raises(ValidationError):
            MONTHLY_PAYLOAD_ADAPTER.validate_python({"version": 2, "slides": [slide]})
    with pytest.raises(ValidationError):
        WEEKLY_PAYLOAD_ADAPTER.validate_python({"version": 2, "slides": [six_days]})


def test_play_dto_round_trips_params() -> None:
    domain = play(
        action="raise_category_cap",
        params={
            "budget_id": "b-1",
            "category_id": "comida",
            "category_name": "Comida",
            "current_target": 300_000,
            "target": 400_000,
        },
    )
    dto = play_dto_from_domain(domain)
    assert dto.action == "raise_category_cap"
    assert params_of(dto) == dict(domain.params)


def test_play_dto_rejects_missing_action_fields() -> None:
    with pytest.raises(ValidationError):
        PLAY_ADAPTER.validate_python(
            {"id": "p", "action": "contribute_goal", "text": "x", "status": "proposed"}
        )


def test_mapper_flattens_and_restores_params() -> None:
    original = play()
    raw = _play_to(original)
    assert raw["target"] == 400_000  # params live as siblings in Mongo
    assert _play_from(raw) == original


# --- periods: the only arithmetic the jobs trust ---


def test_previous_month_crosses_the_year() -> None:
    assert previous_month("2026-08-01") == "2026-07"
    assert previous_month("2026-01-15") == "2025-12"


def test_month_bounds() -> None:
    assert month_bounds("2026-07") == ("2026-07-01", "2026-07-31")
    assert month_bounds("2026-02") == ("2026-02-01", "2026-02-28")
    assert month_bounds("2026-12") == ("2026-12-01", "2026-12-31")


def test_previous_iso_week_on_a_monday() -> None:
    # Monday 2026-08-03 reviews the week that just ended: Jul 27 - Aug 2.
    assert previous_iso_week("2026-08-03") == "2026-W31"
    assert iso_week_bounds("2026-W31") == ("2026-07-27", "2026-08-02")
    assert previous_iso_week_label("2026-W31") == "2026-W30"


def test_round_to_nice() -> None:
    assert round_to_nice(287_450) == 290_000
    assert round_to_nice(1_000) == 1_000
    assert round_to_nice(0) == 0
    assert round_to_nice_down(56_780) == 56_000
    assert round_to_nice_down(999) == 990
