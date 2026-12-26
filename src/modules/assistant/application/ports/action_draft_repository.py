from collections.abc import Sequence
from typing import Protocol
from uuid import UUID

from src.modules.assistant.domain.entities.action_draft import ActionDraft


class ActionDraftRepository(Protocol):
    """Its own store, mirroring `DebtDraftRepository`: the drafts share a lifecycle
    and nothing else."""

    async def save(self, draft: ActionDraft) -> None: ...

    async def save_many(self, drafts: Sequence[ActionDraft]) -> None: ...

    async def find(self, user_id: UUID, draft_id: str) -> ActionDraft | None: ...

    async def find_many(
        self, user_id: UUID, draft_ids: Sequence[str]
    ) -> tuple[ActionDraft, ...]: ...

    async def claim(self, user_id: UUID, draft_id: str) -> bool:
        """Take a pending draft to execute it. `True` for exactly one caller, however
        many confirm at the same time: reading "pending" is not enough, because two
        requests can both read it before either writes."""
        ...

    async def release(self, user_id: UUID, draft_id: str) -> None:
        """Give a claimed draft back: the action was refused and nothing was done."""
        ...
