from dataclasses import dataclass, replace
from uuid import UUID

from src.shared.domain.remind import DEFAULT_REMIND, Remind

DEFAULT_HOUR = 8


@dataclass(frozen=True)
class NotificationSettings:
    """What a person chose about payment reminders.

    Reminders are opt-in: someone who never saved anything has them off. `hour` is
    the hour of *their* day the reminder arrives at. `default_remind` is the notice a
    new subscription starts with. `last_sent_on` is the local date of the last
    reminder sent, which is what keeps a repeated run from notifying twice.
    """

    user_id: UUID
    enabled: bool = False
    hour: int = DEFAULT_HOUR
    default_remind: Remind = DEFAULT_REMIND
    last_sent_on: str | None = None

    @classmethod
    def default(cls, user_id: UUID) -> "NotificationSettings":
        return cls(user_id=user_id)

    def with_changes(self, **changes: object) -> "NotificationSettings":
        """A patched copy. Frozen on purpose: an edit produces a new value."""
        return replace(self, **changes)  # type: ignore[arg-type]
