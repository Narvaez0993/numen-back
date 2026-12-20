"""The tolerant reader for amounts whose format is not guaranteed (a language model's
tool call) and the rescale that keeps a typed number when the home currency changes."""

from decimal import Decimal

import pytest

from src.shared.domain.money import (
    normalize_major_amount,
    parse_major_amount,
    rescale_fractional_minor_units,
    rescale_minor_units,
    to_minor_units,
)

# --- plain inputs read exactly as `to_minor_units` always has ---------------------


@pytest.mark.parametrize(
    ("raw", "code"),
    [
        ("25000", "COP"),
        ("0", "COP"),
        ("12.50", "USD"),
        ("12.5", "USD"),
        ("0.999", "COP"),
        ("0.999", "USD"),
        ("1234.5", "COP"),
        ("1234.567", "USD"),
        ("450", "USD"),
        ("1e3", "COP"),
        (" 25000 ", "COP"),
    ],
)
def test_plain_strings_read_as_before(raw: str, code: str) -> None:
    assert parse_major_amount(raw, code) == to_minor_units(raw.strip(), code)


@pytest.mark.parametrize(
    ("raw", "code", "expected"),
    [
        (25000, "COP", 25000),
        (25000.0, "COP", 25000),
        (12.5, "USD", 1250),
        (12, "USD", 1200),
        (12.505, "USD", 1251),  # a number is never regrouped: three decimals round
        (25.0, "COP", 25),
        (0.5, "COP", 1),
        (Decimal("450"), "USD", 45000),
        (3800000, "COP", 3800000),
    ],
)
def test_numbers_read_as_before(raw: Decimal | int | float, code: str, expected: int) -> None:
    assert parse_major_amount(raw, code) == expected
    assert parse_major_amount(raw, code) == to_minor_units(str(raw), code)


# --- the misformatted strings a model may send -------------------------------------


@pytest.mark.parametrize("raw", ["25.000", "25,000"])
def test_three_digits_after_one_separator_are_thousands_without_decimals(raw: str) -> None:
    assert parse_major_amount(raw, "COP") == 25000


@pytest.mark.parametrize("raw", ["25.000", "25,000"])
def test_three_digits_after_one_separator_are_thousands_with_decimals_too(raw: str) -> None:
    assert parse_major_amount(raw, "USD") == 2500000


@pytest.mark.parametrize(
    ("raw", "code", "expected"),
    [
        ("12,50", "USD", 1250),
        ("12,5", "USD", 1250),
        ("0,99", "EUR", 99),
        ("1.234,50", "USD", 123450),
        ("1,234.50", "USD", 123450),
        ("1.234.567,89", "MXN", 123456789),
        ("1,234,567.89", "MXN", 123456789),
        ("1.234,50", "COP", 1235),
        ("1.000.000", "COP", 1000000),
        ("1,000,000", "COP", 1000000),
        ("3.800.000", "COP", 3800000),
        ("1.000.000", "USD", 100000000),
        ("999.999", "COP", 999999),
        ("+25.000", "COP", 25000),
    ],
)
def test_separators_are_read_by_position(raw: str, code: str, expected: int) -> None:
    assert parse_major_amount(raw, code) == expected


@pytest.mark.parametrize(
    ("raw", "normalized"),
    [
        ("0.999", "0.999"),  # a zero head is a decimal, never a group
        ("0,500", "0.500"),
        ("1234.567", "1234.567"),  # a four-digit head cannot be a group
        ("12.5000", "12.5000"),
        ("12,34", "12.34"),
    ],
)
def test_a_single_separator_that_cannot_group_is_the_decimal_mark(
    raw: str, normalized: str
) -> None:
    assert normalize_major_amount(raw) == normalized


@pytest.mark.parametrize(
    "raw",
    ["1.23.45", "1,2,3", "1.234.56", "12.34,567.8", "1,234,56.7", "1234,567.8", "", "veinte"],
)
def test_what_cannot_be_read_is_refused(raw: str) -> None:
    with pytest.raises(ValueError, match="Invalid amount"):
        parse_major_amount(raw, "USD")


def test_a_negative_amount_is_still_refused() -> None:
    with pytest.raises(ValueError, match="negative"):
        parse_major_amount("-25.000", "COP")


def test_a_boolean_is_not_an_amount() -> None:
    with pytest.raises(ValueError, match="Invalid amount"):
        parse_major_amount(True, "COP")


# --- keeping the typed number across a currency change -----------------------------


def test_the_typed_number_survives_losing_the_decimals() -> None:
    # 1,000,000.00 typed under USD is 100,000,000 cents; under COP it is 1,000,000.
    assert rescale_minor_units(100_000_000, "USD", "COP") == 1_000_000


def test_the_typed_number_survives_gaining_decimals() -> None:
    assert rescale_minor_units(50_000, "COP", "USD") == 5_000_000


def test_the_same_exponent_changes_nothing() -> None:
    assert rescale_minor_units(1250, "USD", "EUR") == 1250
    assert rescale_minor_units(1250, "COP", "COP") == 1250


@pytest.mark.parametrize(
    ("cents", "pesos"),
    [(1250, 13), (1249, 12), (1251, 13), (49, 0), (50, 1), (-1250, -13), (0, 0)],
)
def test_dropping_decimals_rounds_half_up(cents: int, pesos: int) -> None:
    assert rescale_minor_units(cents, "USD", "COP") == pesos


def test_an_unknown_currency_is_refused() -> None:
    with pytest.raises(ValueError, match="Unsupported currency"):
        rescale_minor_units(100, "USD", "JPY")


def test_fractional_amounts_move_without_rounding() -> None:
    assert rescale_fractional_minor_units(123456.5, "USD", "COP") == 1234.565
    assert rescale_fractional_minor_units(1234.565, "COP", "USD") == 123456.5
    assert rescale_fractional_minor_units(980000.0, "COP", "COP") == 980000.0
