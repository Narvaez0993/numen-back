"""An action draft's life after it is staged: shown in the chat, answered on its
card, executed once by the module that owns the rule — or thrown away.
"""

import asyncio
from datetime import UTC, datetime
from typing import Any

import pytest

from src.modules.assistant.application.dto.action_draft import (
    ConfirmActionDraftInputDTO,
    DiscardActionDraftInputDTO,
)
from src.modules.assistant.application.dto.chat import HistoryInputDTO, SendChatInputDTO
from src.modules.assistant.application.dto.parse import ParseCaptureInputDTO
from src.modules.assistant.application.ports.action_executor import ActionCommand
from src.modules.assistant.application.ports.agent_model import ToolCall
from src.modules.assistant.application.use_cases.confirm_action_draft import (
    ConfirmActionDraftUseCase,
)
from src.modules.assistant.application.use_cases.discard_action_draft import (
    DiscardActionDraftUseCase,
)
from src.modules.assistant.application.use_cases.get_chat_history import GetChatHistoryUseCase
from src.modules.assistant.application.use_cases.parse_capture import ParseCaptureUseCase
from src.modules.assistant.application.use_cases.send_chat_message import (
    SendChatMessageUseCase,
)
from src.modules.assistant.domain.entities.action_draft import ActionDraft, ActionRow
from src.modules.assistant.domain.errors import (
    ActionDraftIncompleteError,
    ActionDraftInvalidOverrideError,
    DraftNotFoundError,
    DraftNotPendingError,
)
from src.shared.domain.errors import ConflictError, ValidationError

from .fakes import (
    ACCOUNT_ID,
    CARD_ID,
    CATEGORY_ID,
    PLAN_LIMITS,
    PRICING,
    TODAY,
    USER_ID,
    FakeAccountsReader,
    FakeActionDrafts,
    FakeActionExecutor,
    FakeActionLog,
    FakeAgentModel,
    FakeCategoriesReader,
    FakeChatMessages,
    FakeDebtDrafts,
    FakeDrafts,
    FakeUnitOfWork,
    FakeUsageCounters,
    last_tool_result,
    registry,
    respond_call,
    turn,
)

OTHER_USER = "00000000-0000-0000-0000-000000000002"

INTERNET = {"action": "create", "name": "Internet", "first_charge_on": "2026-08-10"}


def internet(**over: Any) -> ActionDraft:
    """ "Recuérdame pagar el internet los 10": no amount, and nobody said from where."""
    base: dict[str, Any] = {
        "user_id": USER_ID,
        "currency": "COP",
        "entity": "subscription",
        "action": "create",
        "target_id": None,
        "title": "Internet",
        "subtitle": None,
        "rows": (
            ActionRow(field="name", before=None, after="Internet", format="text"),
            ActionRow(field="first_charge_on", before=None, after="2026-08-10", format="date"),
        ),
        "missing": ("source_id",),
        "payload": {"name": "Internet", "frequency": "monthly", "first_charge_on": "2026-08-10"},
        "created_at": datetime(2026, 7, 28, 12, 0, tzinfo=UTC),
    }
    base.update(over)
    return ActionDraft.stage(**base)


def confirm(
    draft: ActionDraft, executor: FakeActionExecutor | None = None
) -> tuple[ConfirmActionDraftUseCase, FakeActionDrafts, FakeActionExecutor]:
    store = FakeActionDrafts([draft])
    executor = executor or FakeActionExecutor()
    case = ConfirmActionDraftUseCase(
        action_drafts=store,
        action_executor=executor,
        accounts_reader=FakeAccountsReader(),
        categories_reader=FakeCategoriesReader(),
    )
    return case, store, executor


def confirm_input(draft: ActionDraft, **overrides: Any) -> ConfirmActionDraftInputDTO:
    return ConfirmActionDraftInputDTO(
        user_id=USER_ID, tier="free", today=TODAY, draft_id=draft.id, overrides=overrides
    )


# --- confirm ----------------------------------------------------------------------


@pytest.mark.asyncio
async def test_confirming_without_the_source_is_refused_and_nothing_runs() -> None:
    draft = internet()
    case, store, executor = confirm(draft)

    with pytest.raises(ActionDraftIncompleteError) as refusal:
        await case.execute(confirm_input(draft))

    assert refusal.value.code == "assistant.action_draft_incomplete"
    assert isinstance(refusal.value, ValidationError)
    assert refusal.value.missing == ("source_id",)
    assert executor.commands == []
    assert store.by_id[draft.id].pending


@pytest.mark.asyncio
async def test_the_cards_answer_completes_the_action_and_it_runs_once() -> None:
    draft = internet()
    case, store, executor = confirm(draft)

    output = await case.execute(confirm_input(draft, source_id=CARD_ID))

    [command] = executor.commands
    assert (command.entity, command.action, command.target_id) == ("subscription", "create", None)
    assert command.payload["source_id"] == CARD_ID
    # Whether the id is an account or a card is ours to know, never the client's.
    assert command.payload["source_type"] == "credit_card"
    assert "amount" not in command.payload
    assert (command.tier, command.today, command.currency) == ("free", TODAY, "COP")
    assert output.draft.status == "confirmed"
    assert output.draft.result_id == "subscription-new"
    assert output.draft.missing == []
    shown = {row.field: row.after for row in output.draft.rows}
    assert shown["source_id"] == "Visa"

    # Idempotent: the second yes finds the draft answered and does nothing.
    with pytest.raises(DraftNotPendingError):
        await case.execute(confirm_input(draft, source_id=CARD_ID))
    assert len(executor.commands) == 1
    assert store.by_id[draft.id].status == "confirmed"


@pytest.mark.asyncio
async def test_the_card_can_correct_what_was_understood() -> None:
    draft = internet(missing=(), payload={**internet().payload, "source_id": ACCOUNT_ID})
    case, _, executor = confirm(draft)

    output = await case.execute(confirm_input(draft, amount=95_000, category_id=CATEGORY_ID))

    assert executor.commands[0].payload["amount"] == 95_000
    rows = {row.field: (row.after, row.format) for row in output.draft.rows}
    assert rows["amount"] == (95_000, "money")
    assert rows["category_id"] == ("Comida", "text")


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "overrides",
    [
        {"source_id": "acc-of-someone-else"},
        {"amount": "95000"},
        {"amount": -1},
        {"first_charge_on": "el 10"},
        {"frequency": "daily"},
        {"name": None},
        {"balance": 10},
    ],
)
async def test_a_bad_answer_is_a_validation_error_and_nothing_runs(
    overrides: dict[str, Any],
) -> None:
    draft = internet()
    case, store, executor = confirm(draft)

    with pytest.raises(ValidationError) as refusal:
        await case.execute(confirm_input(draft, **overrides))

    assert isinstance(refusal.value, ActionDraftInvalidOverrideError)
    assert executor.commands == []
    assert store.by_id[draft.id].pending


@pytest.mark.asyncio
async def test_an_explicit_null_clears_what_may_be_empty() -> None:
    draft = internet(
        action="update",
        target_id="sub-1",
        missing=(),
        payload={"amount": 95_000},
        rows=(ActionRow(field="amount", before=89_900, after=95_000, format="money"),),
    )
    case, _, executor = confirm(draft)

    output = await case.execute(confirm_input(draft, amount=None))

    assert executor.commands[0].payload == {"amount": None}
    assert output.draft.rows[0].after is None
    assert output.draft.result_id == "sub-1"


@pytest.mark.asyncio
async def test_a_cap_can_only_have_its_figure_corrected() -> None:
    draft = internet(
        entity="budget",
        action="set",
        title="Comida",
        missing=(),
        payload={"scope": "category", "category_id": CATEGORY_ID, "target": 600_000},
        rows=(ActionRow(field="target", before=None, after=600_000, format="money"),),
    )
    case, _, executor = confirm(draft)

    with pytest.raises(ActionDraftInvalidOverrideError):
        await case.execute(confirm_input(draft, scope="global"))
    await case.execute(confirm_input(draft, target=700_000))

    assert executor.commands[0].payload["target"] == 700_000


@pytest.mark.asyncio
async def test_what_the_module_refuses_travels_back_and_the_draft_stays_pending() -> None:
    class StillHasMovements(ConflictError):
        code = "accounts.account_in_use"

    draft = internet(
        entity="account", action="delete", target_id=ACCOUNT_ID, missing=(), payload={}
    )
    case, store, _ = confirm(draft, FakeActionExecutor(refuse_with=StillHasMovements("in use")))

    with pytest.raises(StillHasMovements):
        await case.execute(confirm_input(draft))

    assert store.by_id[draft.id].pending
    assert store.saved == []
    # Nothing was done, so it can be tried again once the reason is gone.
    assert store.claimed == set()


@pytest.mark.asyncio
async def test_two_confirms_at_the_same_time_do_it_once() -> None:
    class SlowExecutor(FakeActionExecutor):
        async def execute(self, command: ActionCommand) -> str | None:
            await asyncio.sleep(0)
            return await super().execute(command)

    draft = internet(
        entity="goal",
        action="contribute",
        target_id="goal-1",
        missing=(),
        payload={"amount": 100_000, "account_id": ACCOUNT_ID},
    )
    case, store, executor = confirm(draft, SlowExecutor())

    results = await asyncio.gather(
        *(case.execute(confirm_input(draft)) for _ in range(2)), return_exceptions=True
    )

    assert len(executor.commands) == 1
    assert sum(isinstance(r, DraftNotPendingError) for r in results) == 1
    assert store.by_id[draft.id].status == "confirmed"


@pytest.mark.asyncio
async def test_a_delete_leaves_nothing_to_point_at() -> None:
    draft = internet(action="delete", target_id="sub-1", missing=(), payload={})
    case, _, executor = confirm(draft)

    output = await case.execute(confirm_input(draft))

    assert executor.commands[0].action == "delete"
    assert (output.draft.status, output.draft.result_id) == ("confirmed", None)


@pytest.mark.asyncio
async def test_someone_elses_draft_does_not_exist() -> None:
    draft = internet()
    case, _, executor = confirm(draft)

    with pytest.raises(DraftNotFoundError):
        await case.execute(
            ConfirmActionDraftInputDTO(
                user_id=OTHER_USER,
                tier="free",
                today=TODAY,
                draft_id=draft.id,  # type: ignore[arg-type]
            )
        )
    assert executor.commands == []


# --- discard ----------------------------------------------------------------------


@pytest.mark.asyncio
async def test_discarding_runs_nothing_and_cannot_be_confirmed_after() -> None:
    draft = internet()
    store = FakeActionDrafts([draft])

    output = await DiscardActionDraftUseCase(action_drafts=store).execute(
        DiscardActionDraftInputDTO(user_id=USER_ID, draft_id=draft.id)
    )

    assert output.draft.status == "discarded"
    case = ConfirmActionDraftUseCase(
        action_drafts=store,
        action_executor=FakeActionExecutor(),
        accounts_reader=FakeAccountsReader(),
        categories_reader=FakeCategoriesReader(),
    )
    with pytest.raises(DraftNotPendingError):
        await case.execute(confirm_input(draft, source_id=CARD_ID))
    with pytest.raises(DraftNotPendingError):
        await DiscardActionDraftUseCase(action_drafts=store).execute(
            DiscardActionDraftInputDTO(user_id=USER_ID, draft_id=draft.id)
        )


# --- in the chat ------------------------------------------------------------------


def chat(model: FakeAgentModel, store: FakeActionDrafts, messages: FakeChatMessages, usage: Any):
    return SendChatMessageUseCase(
        agent_model=model,
        tool_registry=registry(),
        chat_messages=messages,
        drafts=FakeDrafts(),
        debt_drafts=FakeDebtDrafts(),
        action_drafts=store,
        usage_counters=usage,
        action_log=FakeActionLog(),
        unit_of_work=FakeUnitOfWork(),
        accounts_reader=FakeAccountsReader(),
        categories_reader=FakeCategoriesReader(),
        plan_limits=PLAN_LIMITS,
        pricing=PRICING,
        model_name="fake-model",
        history_window=24,
        max_tool_iterations=6,
    )


def send(text: str) -> SendChatInputDTO:
    return SendChatInputDTO(
        user_id=USER_ID,
        currency="COP",
        tier="free",
        language="es",
        objective="ahorrar",
        today=TODAY,
        text=text,
    )


def card_for_the_staged_action(messages: Any) -> Any:
    staged = last_tool_result(messages)
    return turn(
        tool_calls=(
            respond_call(
                [
                    {"type": "text", "text": "Te dejé la card para que confirmes."},
                    {"type": "action_draft", "action_draft_id": staged["action_draft_id"]},
                ]
            ),
        )
    )


@pytest.mark.asyncio
async def test_the_chat_stages_an_action_and_answers_with_its_card() -> None:
    model = FakeAgentModel(
        [
            turn(tool_calls=(ToolCall(id="c1", name="manage_subscription", arguments=INTERNET),)),
            card_for_the_staged_action,
        ]
    )
    store, messages, usage = FakeActionDrafts(), FakeChatMessages(), FakeUsageCounters()

    output = await chat(model, store, messages, usage).execute(
        send("recuérdame pagar el internet los 10")
    )

    [saved] = store.saved
    assert saved.pending
    block = output.message.blocks[1]
    assert block.type == "action_draft"
    assert block.action_draft.id == saved.id  # type: ignore[union-attr]
    assert block.action_draft.missing == ["source_id"]  # type: ignore[union-attr]
    # Only the id is stored with the message; the card is filled in on every read.
    assert messages.appended[-1].blocks[1] == {
        "type": "action_draft",
        "action_draft_id": saved.id,
    }
    assert usage.consumed == [{"registrations": 1, "messages": 0}]

    history = await GetChatHistoryUseCase(
        chat_messages=messages, drafts=FakeDrafts(), action_drafts=store
    ).execute(HistoryInputDTO(user_id=USER_ID))
    assert history.messages[-1].blocks[1].action_draft.title == "Internet"  # type: ignore[union-attr]


@pytest.mark.asyncio
async def test_an_action_the_answer_does_not_show_is_never_saved() -> None:
    model = FakeAgentModel(
        [
            turn(tool_calls=(ToolCall(id="c1", name="manage_subscription", arguments=INTERNET),)),
            turn(tool_calls=(respond_call([{"type": "text", "text": "¿De qué cuenta?"}]),)),
        ]
    )
    store = FakeActionDrafts()

    await chat(model, store, FakeChatMessages(), FakeUsageCounters()).execute(send("internet"))

    assert store.saved == []


@pytest.mark.asyncio
async def test_a_card_for_an_action_nobody_staged_is_not_shown() -> None:
    model = FakeAgentModel(
        [
            turn(
                tool_calls=(respond_call([{"type": "action_draft", "action_draft_id": "made-up"}]),)
            ),
            turn(tool_calls=(respond_call([{"type": "text", "text": "Perdón, repíteme."}]),)),
        ]
    )
    store = FakeActionDrafts()

    output = await chat(model, store, FakeChatMessages(), FakeUsageCounters()).execute(
        send("pausa netflix")
    )

    assert all(block.type != "action_draft" for block in output.message.blocks)
    assert store.saved == []


# --- in the capture (voice / quick text) ------------------------------------------


@pytest.mark.asyncio
async def test_the_capture_returns_the_action_next_to_the_other_drafts() -> None:
    model = FakeAgentModel(
        [turn(tool_calls=(ToolCall(id="c1", name="manage_subscription", arguments=INTERNET),))]
    )
    store, usage = FakeActionDrafts(), FakeUsageCounters()
    case = ParseCaptureUseCase(
        agent_model=model,
        tool_registry=registry(),
        drafts=FakeDrafts(),
        debt_drafts=FakeDebtDrafts(),
        action_drafts=store,
        usage_counters=usage,
        action_log=FakeActionLog(),
        unit_of_work=FakeUnitOfWork(),
        accounts_reader=FakeAccountsReader(),
        categories_reader=FakeCategoriesReader(),
        plan_limits=PLAN_LIMITS,
        pricing=PRICING,
        model_name="fake-model",
    )

    output = await case.execute(
        ParseCaptureInputDTO(
            user_id=USER_ID,
            currency="COP",
            tier="free",
            language="es",
            objective="ahorrar",
            today=TODAY,
            text="recuérdame pagar el internet los 10",
            source="voice",
        )
    )

    assert (output.drafts, output.debt_drafts, output.clarification) == ([], [], None)
    [action] = output.action_drafts
    assert (action.entity, action.action, action.title) == ("subscription", "create", "Internet")
    assert action.missing == ["source_id"]
    assert store.saved[0].captured_via == "voice"
    assert usage.consumed == [{"registrations": 1, "messages": 0}]
