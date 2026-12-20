"""Currency metadata shared by every module that stores money.

Amounts are **integers in the currency's minor unit** (USD cents, COP pesos) —
never floats. This module is the single place that knows each currency's exponent
and how it is written: supporting a new one is one row in `_CURRENCIES` (and its
twin in the client's table — the two are a contract and must stay identical).
"""

import re
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Final

NBSP: Final[str] = "\u00a0"


@dataclass(frozen=True)
class CurrencySpec:
    """How one currency is stored and written.

    Separators and the symbol's place belong to the CURRENCY, never to the app's
    language or the device: a Colombian reading in English still sees `$1.234`.
    """

    exponent: int
    """Digits after the decimal point (ISO 4217 minor unit)."""
    symbol: str
    thousands: str
    decimal: str
    symbol_after: bool = False
    gap: str = ""
    """What sits between the symbol and the digits ("S/ 12", "12\u00a0€")."""
    per_usd: int = 1
    """Roughly how many major units one US dollar is. ONLY for sizing default and
    suggested amounts (`scale_cop_constant`) — never for converting money."""


_DOT_COMMA: Final[tuple[str, str]] = (".", ",")
_COMMA_DOT: Final[tuple[str, str]] = (",", ".")


def _spec(
    exponent: int,
    symbol: str,
    separators: tuple[str, str],
    per_usd: int,
    *,
    symbol_after: bool = False,
    gap: str = "",
) -> CurrencySpec:
    thousands, decimal = separators
    return CurrencySpec(
        exponent=exponent,
        symbol=symbol,
        thousands=thousands,
        decimal=decimal,
        symbol_after=symbol_after,
        gap=gap,
        per_usd=per_usd,
    )


_CURRENCIES: Final[dict[str, CurrencySpec]] = {
    "COP": _spec(0, "$", _DOT_COMMA, 4000),
    "USD": _spec(2, "$", _COMMA_DOT, 1),
    "EUR": _spec(2, "€", _DOT_COMMA, 1, symbol_after=True, gap=NBSP),
    "MXN": _spec(2, "$", _COMMA_DOT, 20),
    "CLP": _spec(0, "$", _DOT_COMMA, 950),
    "ARS": _spec(2, "$", _DOT_COMMA, 1000),
    "PEN": _spec(2, "S/", _COMMA_DOT, 4, gap=" "),
    "BRL": _spec(2, "R$", _DOT_COMMA, 5, gap=" "),
    "UYU": _spec(2, "$", _DOT_COMMA, 40),
    "BOB": _spec(2, "Bs", _DOT_COMMA, 7, gap=" "),
    "PYG": _spec(0, "₲", _DOT_COMMA, 7500, gap=" "),
    "CRC": _spec(2, "₡", _DOT_COMMA, 500),
    "GTQ": _spec(2, "Q", _COMMA_DOT, 8),
    "DOP": _spec(2, "RD$", _COMMA_DOT, 60),
    "GBP": _spec(2, "£", _COMMA_DOT, 1),
    "CAD": _spec(2, "$", _COMMA_DOT, 1),
}

SUPPORTED_CURRENCIES: Final[tuple[str, ...]] = tuple(_CURRENCIES)

DEFAULT_CURRENCY: Final[str] = "USD"

SIZING_BASE_CURRENCY: Final[str] = "COP"
"""The currency the product's peso-sized constants were thought in."""


def is_supported_currency(code: str) -> bool:
    return code in _CURRENCIES


def currency_spec(code: str) -> CurrencySpec:
    try:
        return _CURRENCIES[code]
    except KeyError as exc:
        raise ValueError(f"Unsupported currency: {code}") from exc


def minor_unit_exponent(code: str) -> int:
    """Digits after the decimal point for `code` (ISO 4217 minor unit)."""
    return currency_spec(code).exponent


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


def format_money(amount: int, currency: str) -> str:
    """A stored amount the way its currency is written: `$653.700` (COP),
    `$15.99` (USD), `12.345,50\u00a0€` (EUR), `S/ 1,234.50` (PEN).

    Separators and symbol placement follow the currency, not the reader's language.
    Decimals show only when there are any. The sign goes before the symbol.
    A code outside the table is written plainly behind its own code.
    """
    spec = _CURRENCIES.get(currency) or CurrencySpec(
        exponent=0, symbol=currency, thousands=",", decimal=".", gap=" "
    )
    whole, cents = divmod(abs(amount), 10**spec.exponent)
    digits = f"{whole:,}".replace(",", spec.thousands)
    if cents:
        digits = f"{digits}{spec.decimal}{cents:0{spec.exponent}d}"
    sign = "-" if amount < 0 else ""
    if spec.symbol_after:
        return f"{sign}{digits}{spec.gap}{spec.symbol}"
    return f"{sign}{spec.symbol}{spec.gap}{digits}"


def _nice_number(value: Decimal) -> Decimal:
    """The nearest 1, 2 or 5 times a power of ten — nearest by ratio, so 2.5 is 2
    and 3.5 is 5. Ties in the squares below cannot happen (2, 10 and 50 are not
    perfect squares)."""
    power = value.adjusted()
    mantissa = value.scaleb(-power)
    squared = mantissa * mantissa
    if squared < 2:
        step = Decimal(1)
    elif squared < 10:
        step = Decimal(2)
    elif squared < 50:
        step = Decimal(5)
    else:
        step = Decimal(10)
    return step.scaleb(power)


def scale_cop_constant(amount_cop: int, currency: str) -> int:
    """A constant thought in Colombian pesos ("small is up to $40.000"), sized for
    another currency and returned in THAT currency's minor units.

    `amount_cop / 4000 * per_usd(currency)` in major units, rounded to a nice number
    (1/2/5 x 10^n), then to minor units. For COP it is the identity, exactly. This
    sizes defaults and suggestions only — it is never a conversion of someone's money.
    """
    spec = currency_spec(currency)
    if currency == SIZING_BASE_CURRENCY or amount_cop <= 0:
        return amount_cop
    base = _CURRENCIES[SIZING_BASE_CURRENCY]
    major = Decimal(amount_cop) * spec.per_usd / base.per_usd
    minor = _nice_number(major).scaleb(spec.exponent).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
    return max(int(minor), 1)
