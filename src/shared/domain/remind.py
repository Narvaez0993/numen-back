"""When a recurring payment is announced ahead of its day.

Shared because both things that come due on a calendar (a subscription and a loan)
carry the same choice, and the reminder job reads it the same way from either.
"""

from typing import Final, Literal, cast

Remind = Literal["same_day", "day_before", "three_days", "week_before", "none"]

ALLOWED_REMINDS: Final[frozenset[str]] = frozenset(
    {"same_day", "day_before", "three_days", "week_before", "none"}
)
DEFAULT_REMIND: Final[Remind] = "day_before"

# How many days ahead each choice announces the payment. `none` is absent on
# purpose: it has no advance notice at all.
LEAD_DAYS: Final[dict[str, int]] = {
    "same_day": 0,
    "day_before": 1,
    "three_days": 3,
    "week_before": 7,
}


def is_remind(raw: str) -> bool:
    return raw in ALLOWED_REMINDS


def as_remind(raw: str) -> Remind:
    """A stored value read back. Anything unknown (or written before the field
    existed) is the default, so an old document never breaks a read."""
    return cast(Remind, raw) if raw in ALLOWED_REMINDS else DEFAULT_REMIND
