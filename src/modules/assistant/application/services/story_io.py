"""What both story use cases share at their edges: reading every expense of a range
through a capped listing, and turning a composed play into the stored `Play`."""

from uuid import UUID

from src.modules.assistant.application.dto.plays import play_dto_from_domain
from src.modules.assistant.application.ports.movements_reader import (
    MovementRowView,
    MovementsReader,
)
from src.modules.assistant.application.services.corte_composer import ComposedPlay
from src.modules.assistant.domain.entities.agent_output import PLAY_PROPOSED, Play
from src.modules.assistant.domain.periods import month_slices


async def read_expenses(
    reader: MovementsReader, user_id: UUID, date_from: str, date_to: str
) -> tuple[MovementRowView, ...]:
    """Every expense of a range, asked month by month: the listing caps each call."""
    rows: list[MovementRowView] = []
    for first, last in month_slices(date_from, date_to):
        rows.extend(await reader.list(user_id, first, last, "expense"))
    return tuple(rows)


def to_play(composed: ComposedPlay) -> Play:
    play = Play(
        id=composed.id,
        action=composed.draft.action,
        params=composed.draft.params,
        text=composed.text,
        status=PLAY_PROPOSED,
        result_id=None,
        failure_code=None,
        applied_at=None,
    )
    play_dto_from_domain(play)  # composition-time guard: params match the action
    return play
