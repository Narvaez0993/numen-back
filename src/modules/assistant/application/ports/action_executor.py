"""Outbound port: making a confirmed action real.

The adapter hands each action to the use case of the module that owns it — the same
door that module's own screen uses — so every rule (plan limits, "this account still
has movements", name clashes) is checked once, by its owner. Whatever that module
refuses comes back as its own domain error, untouched: the user reads the real
reason, and nothing is ever bypassed.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Protocol
from uuid import UUID


@dataclass(frozen=True)
class ActionCommand:
    user_id: UUID
    tier: str
    currency: str
    today: str
    entity: str
    action: str
    target_id: str | None
    payload: Mapping[str, Any]
    """Field → raw value. A key present with `None` means "clear it"."""


class ActionExecutor(Protocol):
    async def execute(self, command: ActionCommand) -> str | None:
        """Returns the id of what now exists (created or changed), or `None` when
        nothing is left (a delete)."""
        ...
