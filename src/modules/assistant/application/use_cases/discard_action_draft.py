from dataclasses import dataclass

from src.modules.assistant.application.dto.action_draft import (
    ActionDraftDTO,
    ActionDraftOutputDTO,
    DiscardActionDraftInputDTO,
)
from src.modules.assistant.application.ports.action_draft_repository import (
    ActionDraftRepository,
)
from src.modules.assistant.domain.errors import DraftNotFoundError


@dataclass
class DiscardActionDraftUseCase:
    """Discarding never touches anything — the action only ever existed in chat."""

    action_drafts: ActionDraftRepository

    async def execute(self, input_dto: DiscardActionDraftInputDTO) -> ActionDraftOutputDTO:
        draft = await self.action_drafts.find(input_dto.user_id, input_dto.draft_id)
        if draft is None:
            raise DraftNotFoundError()
        discarded = draft.discard()
        await self.action_drafts.save(discarded)
        return ActionDraftOutputDTO(draft=ActionDraftDTO.from_domain(discarded))
