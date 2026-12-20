"""How money is written (separators and symbol placement follow the currency, never
the reader's language) and how peso-sized constants are sized for other currencies."""

import pytest

from src.modules.assistant.application.services.story_texts import money
from src.shared.domain.money import (
    SUPPORTED_CURRENCIES,
    currency_spec,
    format_money,
    is_supported_currency,
    minor_unit_exponent,
    scale_cop_constant,
)

CONTRACT = {
    # code: (exponent, 1.234.567 and 50 minor units written out, per USD)
    "COP": (0, "$123.456.750", 4000),
    "USD": (2, "$1,234,567.50", 1),
    "EUR": (2, "1.234.567,50\u00a0€", 1),
    "MXN": (2, "$1,234,567.50", 20),
    "CLP": (0, "$123.456.750", 950),
    "ARS": (2, "$1.234.567,50", 1000),
    "PEN": (2, "S/ 1,234,567.50", 4),
    "BRL": (2, "R$ 1.234.567,50", 5),
    "UYU": (2, "$1.234.567,50", 40),
    "BOB": (2, "Bs 1.234.567,50", 7),
    "PYG": (0, "₲ 123.456.750", 7500),
    "CRC": (2, "₡1.234.567,50", 500),
    "GTQ": (2, "Q1,234,567.50", 8),
    "DOP": (2, "RD$1,234,567.50", 60),
    "GBP": (2, "£1,234,567.50", 1),
    "CAD": (2, "$1,234,567.50", 1),
}


def test_the_table_is_the_sixteen_currencies_of_the_contract() -> None:
    assert set(SUPPORTED_CURRENCIES) == set(CONTRACT)
    assert len(SUPPORTED_CURRENCIES) == 16
    assert not is_supported_currency("JPY")


@pytest.mark.parametrize("code", sorted(CONTRACT))
def test_each_currency_is_written_its_own_way(code: str) -> None:
    exponent, written, per_usd = CONTRACT[code]
    assert minor_unit_exponent(code) == exponent
    assert currency_spec(code).per_usd == per_usd
    assert format_money(123_456_750, code) == written


@pytest.mark.parametrize(
    ("amount", "expected"),
    [
        (0, "$0"),
        (900, "$900"),
        (89_900, "$89.900"),
        (653_700, "$653.700"),
        (1_234_567, "$1.234.567"),
        (-77_750, "-$77.750"),
    ],
)
def test_pesos_read_exactly_as_they_always_did_in_spanish(amount: int, expected: str) -> None:
    assert format_money(amount, "COP") == expected
    assert money(amount, "COP", "es") == expected


def test_the_language_no_longer_moves_the_separators() -> None:
    assert money(89_900, "COP", "en") == "$89.900"
    assert money(1_599, "USD", "es") == "$15.99"


@pytest.mark.parametrize(
    ("amount", "code", "expected"),
    [
        (1_500, "USD", "$15"),  # decimals only when there are any
        (1_505, "USD", "$15.05"),
        (5, "USD", "$0.05"),
        (1_234_550, "EUR", "12.345,50\u00a0€"),
        (-123_450, "EUR", "-1.234,50\u00a0€"),
        (-123_450, "PEN", "-S/ 1,234.50"),
        (2_000, "GBP", "£20"),
    ],
)
def test_decimals_and_the_sign(amount: int, code: str, expected: str) -> None:
    assert format_money(amount, code) == expected


def test_an_unknown_code_is_written_plainly_instead_of_failing() -> None:
    assert format_money(1_234, "JPY") == "JPY 1,234"


# --- sizing peso-sized constants ---


@pytest.mark.parametrize("amount", [1, 7, 10_000, 12_345, 40_000, 999_999])
def test_sizing_a_peso_constant_for_pesos_is_the_identity(amount: int) -> None:
    assert scale_cop_constant(amount, "COP") == amount


@pytest.mark.parametrize(
    ("code", "floor", "ceiling"),
    [
        ("USD", 200, 1_000),  # 2.5 → US$2; US$10 — in cents
        ("EUR", 200, 1_000),
        ("MXN", 5_000, 20_000),  # MX$50 - MX$200
        ("CLP", 2_000, 10_000),  # 2.375 → $2.000; 9.500 → $10.000 (no decimals)
        ("ARS", 200_000, 1_000_000),  # $2.000 (2.500 → 2.000) - $10.000
        ("PEN", 1_000, 5_000),  # S/ 10 - S/ 50 (40 → 50)
        ("BRL", 1_000, 5_000),
        ("UYU", 10_000, 50_000),
        ("BOB", 2_000, 5_000),  # 17,5 → 20; 70 → 50
        ("PYG", 20_000, 100_000),
        ("CRC", 100_000, 500_000),
        ("GTQ", 2_000, 10_000),
        ("DOP", 20_000, 50_000),  # 150 → 200; 600 → 500
        ("GBP", 200, 1_000),
        ("CAD", 200, 1_000),
    ],
)
def test_the_small_purchase_band_sized_for_each_currency(
    code: str, floor: int, ceiling: int
) -> None:
    assert scale_cop_constant(10_000, code) == floor
    assert scale_cop_constant(40_000, code) == ceiling


def test_every_sized_constant_is_a_nice_number_in_major_units() -> None:
    for code in SUPPORTED_CURRENCIES:
        if code == "COP":
            continue
        for amount in (3_000, 10_000, 25_000, 40_000, 150_000, 1_000_000):
            sized = scale_cop_constant(amount, code)
            assert sized > 0
            assert str(sized).rstrip("0") in {"1", "2", "5"}, (code, amount, sized)


def test_sizing_rejects_a_currency_outside_the_table_and_keeps_zero() -> None:
    assert scale_cop_constant(0, "USD") == 0
    with pytest.raises(ValueError, match="Unsupported currency"):
        scale_cop_constant(10_000, "JPY")
