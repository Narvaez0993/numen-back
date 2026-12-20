"""Currency metadata shared by every module that stores money.

Amounts are **integers in the currency's minor unit** (USD cents, COP pesos) —
never floats. This module is the single place that knows the exponent per
currency: supporting a new one is one entry here (and its twin in the client's
`MINOR_UNIT_EXPONENT` table).
"""

import re
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Final

_MINOR_UNIT_EXPONENTS: Final[dict[str, int]] = {
    "COP": 0,
    "USD": 2,
    "EUR": 2,
    "MXN": 2,
}

SUPPORTED_CURRENCIES: Final[tuple[str, ...]] = tuple(_MINOR_UNIT_EXPONENTS)

DEFAULT_CURRENCY: Final[str] = "USD"


def is_supported_currency(code: str) -> bool:
    return code in _MINOR_UNIT_EXPONENTS


def minor_unit_exponent(code: str) -> int:
    """Digits after the decimal point for `code` (ISO 4217 minor unit)."""
    try:
        return _MINOR_UNIT_EXPONENTS[code]
    except KeyError as exc:
        raise ValueError(f"Unsupported currency: {code}") from exc


def to_minor_units(major: Decimal | str, code: str) -> int:
    """Convert a major-unit amount ("25000", "12.50") to the stored integer.

    Humans (and language models) speak in major units; storage is minor units.
    Rounds half up — 12.505 USD is 1251 cents, matching what a person expects.
    """
    try:
        quantity = Decimal(major)
    except InvalidOperation as exc:
        raise ValueError(f"Invalid amount: {major!r}") from exc
    if quantity.is_nan() or quantity.is_infinite():
        raise ValueError(f"Invalid amount: {major!r}")
    if quantity < 0:
        raise ValueError("Amount cannot be negative")
    scaled = quantity.scaleb(minor_unit_exponent(code)).quantize(
        Decimal("1"), rounding=ROUND_HALF_UP
    )
    return int(scaled)


# Digits with "." and/or "," between them, optionally signed: the only shape the
# tolerant reader reinterprets. Anything else ("1e3", "NaN", words) keeps the strict
# reading of `to_minor_units`.
_SEPARATED_NUMBER = re.compile(r"^[+-]?\d+(?:[.,]\d+)+$")
_GROUP_OF_THREE = re.compile(r"^\d{3}$")


def _is_grouping(groups: list[str]) -> bool:
    """`["1", "234", "567"]`: a 1-3 digit head that is not a lone/leading zero,
    then groups of exactly three."""
    head, *rest = groups
    return (
        1 <= len(head) <= 3
        and not head.startswith("0")
        and bool(rest)
        and all(_GROUP_OF_THREE.match(group) for group in rest)
    )


def normalize_major_amount(raw: Decimal | int | float | str) -> Decimal | str:
    """A major-unit amount as it may arrive from a person or a language model,
    reduced to what `to_minor_units` reads: a plain number with "." for decimals.

    Numbers pass through untouched (a float goes by its shortest repr, exactly as
    `str()` would write it). Strings with no "." or "," pass through too, so the
    strict reader still decides what is invalid. Only separated digit strings are
    reinterpreted:

    - both separators present: the last one is the decimal mark, the other groups
      thousands (`1.234,50` and `1,234.50` are both 1234.50);
    - one separator repeated: thousands (`1.000.000`);
    - one separator, once, followed by exactly three digits after a 1-3 digit head:
      thousands (`25.000` and `25,000` are 25000) — nobody writes three decimals of
      money, and reading it as 25 is the 1000x error this exists to prevent;
    - one separator, once, otherwise: the decimal mark (`12,50` is 12.50).

    The rule does not depend on the currency: the exponent only matters afterwards,
    when `to_minor_units` rounds to the currency's minor unit.
    """
    if isinstance(raw, bool):
        raise ValueError(f"Invalid amount: {raw!r}")
    if isinstance(raw, Decimal | int):
        return Decimal(raw)
    if isinstance(raw, float):
        return str(raw)
    text = raw.strip()
    if not _SEPARATED_NUMBER.match(text):
        return text
    sign = "-" if text.startswith("-") else ""
    digits = text.lstrip("+-")
    has_dot, has_comma = "." in digits, "," in digits
    if has_dot and has_comma:
        decimal_mark = "." if digits.rfind(".") > digits.rfind(",") else ","
        grouping_mark = "," if decimal_mark == "." else "."
        whole, _, fraction = digits.rpartition(decimal_mark)
        groups = whole.split(grouping_mark)
        if grouping_mark in fraction or decimal_mark in whole or not _is_grouping(groups):
            raise ValueError(f"Invalid amount: {raw!r}")
        return f"{sign}{''.join(groups)}.{fraction}"
    mark = "." if has_dot else ","
    groups = digits.split(mark)
    if _is_grouping(groups):
        return f"{sign}{''.join(groups)}"
    if len(groups) == 2:
        return f"{sign}{groups[0]}.{groups[1]}"
    raise ValueError(f"Invalid amount: {raw!r}")


def parse_major_amount(raw: Decimal | int | float | str, code: str) -> int:
    """`to_minor_units` for amounts whose format is not guaranteed (see
    `normalize_major_amount`). Plain numbers read exactly as `to_minor_units` does."""
    return to_minor_units(normalize_major_amount(raw), code)


def rescale_minor_units(amount: int, from_code: str, to_code: str) -> int:
    """Move a stored amount to another currency's minor unit **keeping the number
    the person typed**: 50.000 stays 50.000.

    This is a correction of the label, never a conversion — no exchange rate is
    involved. `1,000,000.00` typed under USD is stored as 100,000,000 cents; under
    COP the same typed number is 1,000,000 pesos. Rounds half up when the new
    currency has fewer decimals.
    """
    shift = minor_unit_exponent(to_code) - minor_unit_exponent(from_code)
    if shift == 0:
        return amount
    return int(Decimal(amount).scaleb(shift).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def rescale_fractional_minor_units(amount: float, from_code: str, to_code: str) -> float:
    """`rescale_minor_units` for the few amounts stored as non-integer minor units
    (a loan's payment). Not rounded: those figures are fractional on purpose."""
    shift = minor_unit_exponent(to_code) - minor_unit_exponent(from_code)
    if shift == 0:
        return amount
    return float(Decimal(str(amount)).scaleb(shift))


def format_money(amount: int, currency: str, lang: str) -> str:
    """`$653.700` in Spanish, `$653,700` in English; cents only when there are any."""
    exponent = _MINOR_UNIT_EXPONENTS.get(currency, 0)
    value = Decimal(abs(amount)).scaleb(-exponent)
    whole = int(value)
    cents = int((value - whole).scaleb(exponent)) if exponent else 0
    thousands, decimal_mark = (".", ",") if lang == "es" else (",", ".")
    digits = f"{whole:,}".replace(",", thousands)
    fraction = f"{decimal_mark}{cents:0{exponent}d}" if cents else ""
    symbol = "€" if currency == "EUR" else "$"
    sign = "-" if amount < 0 else ""
    return f"{sign}{symbol}{digits}{fraction}"
