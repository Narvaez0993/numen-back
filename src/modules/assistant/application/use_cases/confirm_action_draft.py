"""Confirming an action draft — the moment "do this in the app" becomes real.

The card may answer what was missing and correct what was understood. Those answers
are checked against the same table the tool was built from, the action is handed to
the module that owns it, and only then is the draft marked done. Whatever that module
refuses (a plan limit, an account that still has movements) travels back as its own
error and the draft stays pending: nothing is bypassed, and the person can fix it or
discard it.
"""

from dataclasses import dataclass
from typing import Any

from src.modules.assistant.application.dto.action_draft import (
    ActionDraftDTO,
    ActionDraftOutputDTO,
    ConfirmActionDraftInputDTO,
)
from src.modules.assistant.application.ports.accounts_reader import AccountsReader
from src.modules.assistant.application.ports.action_draft_repository import (
    ActionDraftRepository,
)
from src.modules.assistant.application.ports.action_executor import (
    ActionCommand,
    ActionExecutor,
)
from src.modules.assistant.application.ports.categories_reader import CategoriesReader
from src.modules.assistant.application.services.action_catalog import (
    BY_KEY,
    RefCatalog,
    answered_rows,
    missing_of,
    parse_answer,
    with_source_type,
)
from src.modules.assistant.domain.entities.action_draft import ActionDraft
from src.modules.assistant.domain.errors import (
    ActionDraftIncompleteError,
    ActionDraftInvalidOverrideError,
    ActionNotSupportedError,
    DraftNotFoundError,
    DraftNotPendingError,
)
from src.shared.domain.errors import DomainError


@dataclass
class ConfirmActionDraftUseCase:
    action_drafts: ActionDraftRepository
    action_executor: ActionExecutor
    accounts_reader: AccountsReader
    categories_reader: CategoriesReader

    async def execute(self, input_dto: ConfirmActionDraftInputDTO) -> ActionDraftOutputDTO:
        draft = await self.action_drafts.find(input_dto.user_id, input_dto.draft_id)
        if draft is None:
            raise DraftNotFoundError()
        # A draft already answered stops here, before anything is executed.
        draft.ensure_pending()

        edited = await self._answered(draft, input_dto.overrides)
        if edited.missing:
            raise ActionDraftIncompleteError(edited.missing)

        # The idempotency guard: two confirms that both read "pending" meet here, and
        # only one goes on. If the process dies past this point the draft stays taken:
        # asking again is a small nuisance, moving the money twice is not.
        if not await self.action_drafts.claim(edited.user_id, edited.id):
            raise DraftNotPendingError()
        try:
            result_id = await self.action_executor.execute(
                ActionCommand(
                    user_id=edited.user_id,
                    tier=input_dto.tier,
                    currency=edited.currency,
                    today=input_dto.today,
                    entity=edited.entity,
                    action=edited.action,
                    target_id=edited.target_id,
                    payload=edited.payload,
                )
            )
        except DomainError:
            # A module's own refusal comes before it writes: the draft goes back.
            await self.action_drafts.release(edited.user_id, edited.id)
            raise
        confirmed = edited.confirm(result_id)
        await self.action_drafts.save(confirmed)
        return ActionDraftOutputDTO(draft=ActionDraftDTO.from_domain(confirmed))

    async def _answered(self, draft: ActionDraft, overrides: dict[str, Any]) -> ActionDraft:
        entity = BY_KEY.get(draft.entity)
        action = entity.actions.get(draft.action) if entity is not None else None
        if entity is None or action is None:
            raise ActionNotSupportedError(draft.entity, draft.action)
        if not overrides:
            return draft

        editable = set(action.fields)
        if draft.entity == "budget":
            # WHICH cap was settled when the draft was staged (it decided whether this
            # creates one or changes one); the card can only correct the figure.
            editable &= {"target"}
        unknown = sorted(set(overrides) - editable)
        if unknown:
            raise ActionDraftInvalidOverrideError(f"Field(s) not editable here: {unknown}")

        refs = RefCatalog(
            accounts_reader=self.accounts_reader,
            categories_reader=self.categories_reader,
            user_id=draft.user_id,
            currency=draft.currency,
        )
        answers: dict[str, Any] = {}
        try:
            for name, raw in overrides.items():
                spec = entity.fields[name]
                value = parse_answer(spec, raw)
                if value is not None and spec.ref is not None:
                    await refs.name_of(spec, value)
                answers[name] = value
        except (ValueError, TypeError) as exc:
            raise ActionDraftInvalidOverrideError(str(exc)) from exc

        payload = {**draft.payload, **answers}
        await with_source_type(payload, refs)
        return draft.answered(
            payload=payload,
            rows=await answered_rows(entity, draft.rows, answers, refs),
            missing=missing_of(action, payload),
        )
