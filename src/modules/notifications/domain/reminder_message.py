"""The one push a person gets for the payments near them, in their language."""

from dataclasses import dataclass

from src.modules.notifications.domain.due_payments import DueItem
from src.shared.domain.money import format_money

ES = "es"
EN = "en"
MAX_LINES = 5

_WHEN: dict[str, dict[int, str]] = {
    ES: {0: "hoy", 1: "mañana", 3: "en 3 días", 7: "en una semana"},
    EN: {0: "today", 1: "tomorrow", 3: "in 3 days", 7: "in a week"},
}
_ADVANCE_TITLE: dict[str, dict[int, str]] = {
    ES: {
        1: "Mañana se paga {name}",
        3: "En 3 días se paga {name}",
        7: "En una semana se paga {name}",
    },
    EN: {
        1: "{name} is due tomorrow",
        3: "{name} is due in 3 days",
        7: "{name} is due in a week",
    },
}
# A subscription charges on its own, so the day it is due is a question; a loan is
# something the person pays, so it is a nudge.
_TODAY_TITLE: dict[str, dict[str, str]] = {
    ES: {"subscription": "¿{name} ya te cobró?", "loan": "Hoy se paga {name}"},
    EN: {"subscription": "Did {name} charge you yet?", "loan": "{name} is due today"},
}
# No amount means a bill the person pays themselves (nobody knows the number until
# it arrives), so its day reads as a nudge and asks for the amount afterwards.
_NO_AMOUNT_TODAY_TITLE = {ES: "Hoy se paga {name}", EN: "{name} is due today"}
_NO_AMOUNT_TODAY_BODY = {
    ES: "Cuando lo pagues, anota cuánto fue.",
    EN: "Once you pay it, log how much it was.",
}
_SEVERAL_TITLE = {ES: "Tienes {n} pagos cerca", EN: "You have {n} payments coming up"}
_MORE = {ES: "y {k} más", EN: "and {k} more"}


@dataclass(frozen=True)
class ReminderMessage:
    title: str
    body: str


def _lang(language: str) -> str:
    return EN if language == EN else ES


def _amount(item: DueItem, lang: str) -> str:
    """Empty when there is nothing to state: "$0" would read as a mistake."""
    if item.amount is None or item.amount <= 0:
        return ""
    return format_money(item.amount, item.currency, lang)


def _line(item: DueItem, lang: str) -> str:
    parts = [item.name, _WHEN[lang][item.days_ahead], _amount(item, lang)]
    return " · ".join(part for part in parts if part)


def compose_reminder(items: list[DueItem], language: str) -> ReminderMessage:
    """One message for all of them. `items` come soonest first and are not empty."""
    lang = _lang(language)
    if len(items) == 1:
        item = items[0]
        if item.amount is None and item.days_ahead == 0:
            return ReminderMessage(
                title=_NO_AMOUNT_TODAY_TITLE[lang].format(name=item.name),
                body=_NO_AMOUNT_TODAY_BODY[lang],
            )
        template = (
            _TODAY_TITLE[lang][item.kind]
            if item.days_ahead == 0
            else _ADVANCE_TITLE[lang][item.days_ahead]
        )
        return ReminderMessage(title=template.format(name=item.name), body=_amount(item, lang))

    lines = [_line(item, lang) for item in items[:MAX_LINES]]
    rest = len(items) - MAX_LINES
    if rest > 0:
        lines.append(_MORE[lang].format(k=rest))
    return ReminderMessage(
        title=_SEVERAL_TITLE[lang].format(n=len(items)),
        body="\n".join(lines),
    )
