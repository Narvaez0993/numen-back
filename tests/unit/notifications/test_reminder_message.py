"""The one push for the payments near a person, in their language."""

import pytest

from src.modules.notifications.domain.due_payments import DueItem, PaymentKind
from src.modules.notifications.domain.reminder_message import compose_reminder


def item(
    name: str = "Netflix",
    days_ahead: int = 1,
    *,
    amount: int | None = 89_900,
    kind: PaymentKind = "subscription",
    currency: str = "COP",
) -> DueItem:
    return DueItem(name=name, amount=amount, currency=currency, days_ahead=days_ahead, kind=kind)


@pytest.mark.parametrize(
    ("days_ahead", "language", "title", "body"),
    [
        (1, "es", "Mañana se paga Netflix", "$89.900"),
        (3, "es", "En 3 días se paga Netflix", "$89.900"),
        (7, "es", "En una semana se paga Netflix", "$89.900"),
        (1, "en", "Netflix is due tomorrow", "$89,900"),
        (3, "en", "Netflix is due in 3 days", "$89,900"),
        (7, "en", "Netflix is due in a week", "$89,900"),
    ],
)
def test_one_payment_ahead_names_it_and_says_when(
    days_ahead: int, language: str, title: str, body: str
) -> None:
    message = compose_reminder([item(days_ahead=days_ahead)], language)

    assert (message.title, message.body) == (title, body)


@pytest.mark.parametrize(
    ("kind", "language", "title"),
    [
        ("subscription", "es", "¿Netflix ya te cobró?"),
        ("subscription", "en", "Did Netflix charge you yet?"),
        ("loan", "es", "Hoy se paga Netflix"),
        ("loan", "en", "Netflix is due today"),
    ],
)
def test_one_payment_due_today_asks_about_a_charge_and_nudges_about_a_loan(
    kind: PaymentKind, language: str, title: str
) -> None:
    message = compose_reminder([item(days_ahead=0, kind=kind)], language)

    assert message.title == title
    assert message.body == ("$89.900" if language == "es" else "$89,900")


def test_an_amount_of_zero_is_left_out() -> None:
    assert compose_reminder([item(amount=0)], "es").body == ""

    several = compose_reminder([item(amount=0, days_ahead=0), item("Spotify")], "es")
    assert several.body == "Netflix · hoy\nSpotify · mañana · $89.900"


def test_several_payments_are_one_message_with_a_line_each() -> None:
    items = [
        item("Spotify", 0, amount=16_900),
        item("Netflix", 1),
        item("Hipoteca", 3, amount=1_720_720, kind="loan"),
        item("Dominio", 7, amount=4_999, currency="USD"),
    ]

    spanish = compose_reminder(items, "es")
    assert spanish.title == "Tienes 4 pagos cerca"
    assert spanish.body.split("\n") == [
        "Spotify · hoy · $16.900",
        "Netflix · mañana · $89.900",
        "Hipoteca · en 3 días · $1.720.720",
        "Dominio · en una semana · $49,99",
    ]

    english = compose_reminder(items, "en")
    assert english.title == "You have 4 payments coming up"
    assert english.body.split("\n") == [
        "Spotify · today · $16,900",
        "Netflix · tomorrow · $89,900",
        "Hipoteca · in 3 days · $1,720,720",
        "Dominio · in a week · $49.99",
    ]


@pytest.mark.parametrize(("language", "more"), [("es", "y 2 más"), ("en", "and 2 more")])
def test_past_five_lines_the_rest_are_only_counted(language: str, more: str) -> None:
    message = compose_reminder([item(f"Pago {n}") for n in range(1, 8)], language)

    lines = message.body.split("\n")
    assert len(lines) == 6
    assert lines[4].startswith("Pago 5 · ")
    assert lines[5] == more
    assert "7" in message.title


def test_exactly_five_payments_need_no_count() -> None:
    lines = compose_reminder([item(f"Pago {n}") for n in range(1, 6)], "es").body.split("\n")

    assert len(lines) == 5


def test_a_language_the_app_does_not_speak_falls_back_to_spanish() -> None:
    assert compose_reminder([item()], "pt").title == "Mañana se paga Netflix"


@pytest.mark.parametrize(
    ("language", "title", "body"),
    [
        ("es", "Hoy se paga Internet", "Cuando lo pagues, anota cuánto fue."),
        ("en", "Internet is due today", "Once you pay it, log how much it was."),
    ],
)
def test_a_payment_with_no_amount_due_today_is_a_nudge_that_asks_how_much_it_was(
    language: str, title: str, body: str
) -> None:
    """Nobody knows the number until the bill arrives, so there is no "did it charge
    you?" and no "$0" — only the day, and what to do after."""
    message = compose_reminder([item("Internet", 0, amount=None)], language)

    assert (message.title, message.body) == (title, body)


@pytest.mark.parametrize(
    ("language", "title"),
    [("es", "Mañana se paga Internet"), ("en", "Internet is due tomorrow")],
)
def test_a_payment_with_no_amount_ahead_says_when_and_states_no_figure(
    language: str, title: str
) -> None:
    message = compose_reminder([item("Internet", 1, amount=None)], language)

    assert (message.title, message.body) == (title, "")


def test_among_several_a_payment_with_no_amount_is_a_line_without_a_figure() -> None:
    several = compose_reminder([item("Internet", 0, amount=None), item("Spotify")], "es")

    assert several.title == "Tienes 2 pagos cerca"
    assert several.body == "Internet · hoy\nSpotify · mañana · $89.900"
