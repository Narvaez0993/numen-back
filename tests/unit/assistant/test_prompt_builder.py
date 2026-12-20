"""What the agent is told about money depends on the currency the person keeps:
peso slang for pesos, neutral guidance for everyone else."""

import pytest

from src.modules.assistant.application.ports.accounts_reader import AccountsView
from src.modules.assistant.application.services import prompt_builder
from src.modules.assistant.application.services.prompt_builder import ContextFacts
from src.modules.assistant.application.services.tool_registry import (
    STAGE_DEBT_PAYMENT_TOOL,
    STAGE_DEBT_TOOL,
    STAGE_TOOL,
)
from src.shared.domain.money import SUPPORTED_CURRENCIES
from tests.unit.assistant.fakes import registry

PESO_SLANG = (
    "lucas",
    "25 mil",
    "50 mil",
    "20 mil",
    "debe 5.000",
    "pagó 2.000",
    "Colombia",
    "millones",
)
AMOUNT_FORMAT_LINE = {
    "es": '"." como único separador decimal',
    "en": '"." as the only decimal separator',
}


def test_a_peso_user_in_spanish_keeps_the_colombian_money_talk() -> None:
    system = prompt_builder.system_for("es", "COP")
    assert '("pagué 25 mil de almuerzo")' in system
    assert '"le presté 50 mil a Andrés", "mi amigo me debe 5.000"' in system
    assert '("25 lucas" / "25 mil" → 25000; "gasté 12.50" → 12.50)' in system
    assert 'En Colombia "lucas" y "mil" multiplican por mil' in system
    assert '"3 millones 800" → 3800000' in system


@pytest.mark.parametrize("currency", [c for c in SUPPORTED_CURRENCIES if c != "COP"])
@pytest.mark.parametrize("language", ["es", "en"])
def test_any_other_currency_gets_neutral_guidance(language: str, currency: str) -> None:
    system = prompt_builder.system_for(language, currency)
    for slang in PESO_SLANG:
        assert slang not in system, slang
    assert "decimal" in system  # points at the code and decimals the context carries
    assert system == prompt_builder.system_for(language, "USD")  # one cached prefix


def test_a_peso_user_in_english_is_told_the_slang_too() -> None:
    system = prompt_builder.system_for("en", "COP")
    assert '"25 lucas" / "25 mil" → 25000' in system
    assert system != prompt_builder.system_for("en", "USD")


@pytest.mark.parametrize("currency", ["COP", "EUR"])
@pytest.mark.parametrize("language", ["es", "en"])
def test_the_plain_number_rule_of_stage_one_stays_for_everyone(
    language: str, currency: str
) -> None:
    system = prompt_builder.system_for(language, currency)
    assert AMOUNT_FORMAT_LINE[language] in system
    assert "{" not in system  # every placeholder was filled


def test_an_unknown_language_reads_as_spanish() -> None:
    assert prompt_builder.system_for("fr", "COP") == prompt_builder.system_for("es", "COP")


def test_the_capture_instruction_uses_peso_examples_only_for_pesos() -> None:
    pesos = prompt_builder.capture_instruction("es", "COP")
    assert "'10 mil en café, 5 mil en papitas'" in pesos
    assert "'le presté 50 mil a Andrés', 'mi amigo me debe 5.000'" in pesos
    euros = prompt_builder.capture_instruction("es", "EUR")
    for slang in PESO_SLANG:
        assert slang not in euros, slang
    assert "'10 en café, 5 en papitas'" in euros
    assert prompt_builder.capture_instruction("en", "COP") == prompt_builder.capture_instruction(
        "en", "GBP"
    )


def test_the_context_carries_the_currency_code_and_its_decimals() -> None:
    def context(currency: str) -> str:
        facts = ContextFacts(
            today="2026-12-19",
            currency=currency,
            objective=None,
            registrations_used=0,
            registrations_limit=10,
            messages_used=0,
            messages_limit=10,
        )
        accounts = AccountsView(
            currency=currency,
            net_balance=0,
            debit_total=0,
            cash_total=0,
            card_debt_total=0,
            accounts=(),
            credit_cards=(),
        )
        return prompt_builder.build_context(facts, accounts, ())

    assert "currency: CLP (minor-unit exponent 0)" in context("CLP")
    assert "currency: GBP (minor-unit exponent 2)" in context("GBP")


def test_tool_descriptions_teach_no_spanish_magnitude_words() -> None:
    specs = {spec.name: spec for spec in registry().specs()}
    for name in (STAGE_TOOL, STAGE_DEBT_TOOL, STAGE_DEBT_PAYMENT_TOOL):
        text = repr(specs[name])
        for slang in (*PESO_SLANG, " mil'", "pesos"):
            assert slang not in text, (name, slang)
        # The stage-1 number format and the magnitude rule are still there.
        assert "NO thousands separators" in text
        assert "MULTIPLIES what comes before it" in text
