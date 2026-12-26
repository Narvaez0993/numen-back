"""What the agent is told about the app. The prompt is the only place the model
learns what it can do, so a capability missing here is a capability it will deny."""

import re

import pytest

from src.modules.assistant.application.dto.blocks import NAVIGATE_ROUTES
from src.modules.assistant.application.services.action_catalog import ENTITIES
from src.modules.assistant.application.services.prompt_builder import (
    capture_instruction,
    system_for,
)


@pytest.mark.parametrize("language", ["es", "en"])
def test_the_prompt_names_every_tool_that_does_something(language: str) -> None:
    prompt = system_for(language)

    for entity in ENTITIES:
        assert entity.tool in prompt
    assert "action_draft" in prompt
    assert "stage_movement_draft" in prompt
    assert "stage_debt_payment_draft" in prompt


@pytest.mark.parametrize("language", ["es", "en"])
def test_the_prompt_is_static_so_it_can_be_cached(language: str) -> None:
    assert system_for(language) == system_for(language)
    assert "{" not in system_for(language)


def test_the_prompt_no_longer_denies_what_it_can_now_do() -> None:
    assert "aún no sabes" not in system_for("es")
    assert "cannot create" not in system_for("en")


@pytest.mark.parametrize(
    ("language", "phrases"),
    [
        ("es", ["Créditos del banco", "Avisos de pagos", "Android", "Pagos fijos", "el día antes"]),
        ("en", ["Bank loans", "Payment reminders", "Android", "Recurring payments", "day before"]),
    ],
)
def test_the_prompt_describes_the_whole_app(language: str, phrases: list[str]) -> None:
    prompt = system_for(language)

    for phrase in phrases:
        assert phrase in prompt


@pytest.mark.parametrize(
    ("language", "never_done", "never_guess"),
    [
        ("es", "Nada queda hecho hasta que el usuario confirma", "Nunca adivines"),
        ("en", "Nothing is done until the user confirms", "Never guess"),
    ],
)
def test_the_honesty_rules_stay(language: str, never_done: str, never_guess: str) -> None:
    prompt = system_for(language)

    assert never_done in prompt
    assert never_guess in prompt


@pytest.mark.parametrize("language", ["es", "en"])
def test_every_route_the_prompt_offers_is_one_the_app_allows(language: str) -> None:
    prompt = system_for(language)

    offered = set(re.findall(r"\(/([a-z-]+(?:/[a-z-]+)*)\)", prompt))
    assert offered
    assert {f"/{route}" for route in offered} <= set(NAVIGATE_ROUTES)


@pytest.mark.parametrize("language", ["es", "en"])
def test_the_capture_knows_a_reminder_is_a_recurring_payment(language: str) -> None:
    instruction = capture_instruction(language)

    assert "manage_subscription" in instruction
    assert "manage_" in instruction
