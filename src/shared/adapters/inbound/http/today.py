"""The caller's local day, for endpoints whose answer depends on "today".

Second module to need it (Home, and now subscriptions), so it lives here instead of
being copied: without it, "spent today", "days left" and "what gets charged today"
are off by a few hours a day for anyone far from UTC — and the app is global-first.
It also makes those endpoints deterministic in tests.
"""

from datetime import UTC, datetime

from src.shared.domain.errors import ValidationError
from src.shared.domain.timezones import local_today


def resolve_today(raw: str | None, timezone: str) -> str:
    """`YYYY-MM-DD` from the query — the client's word wins — or, when absent, the
    day it is right now in the caller's own time zone."""
    if raw is None:
        return local_today(datetime.now(UTC), timezone).isoformat()
    try:
        return datetime.strptime(raw, "%Y-%m-%d").date().isoformat()
    except ValueError as exc:
        raise ValidationError(f"Invalid date: {raw} (expected YYYY-MM-DD)") from exc
