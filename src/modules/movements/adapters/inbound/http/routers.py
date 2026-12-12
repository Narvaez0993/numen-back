from fastapi import APIRouter, Depends, Header, Query, status

from src.modules.movements.adapters.inbound.http.schemas import (
    CreateMovementRequest,
    MovementResponse,
    MovementsListResponse,
    MovementSummaryResponse,
    UpdateMovementRequest,
)
from src.modules.movements.application.dto.list_movements import ListMovementsInputDTO
from src.modules.movements.application.dto.movement_commands import (
    CreateMovementInputDTO,
    DeleteMovementInputDTO,
    UpdateMovementInputDTO,
)
from src.modules.movements.application.dto.movement_summary import (
    SummarizeMovementsInputDTO,
)
from src.modules.movements.application.use_cases.create_movement import CreateMovementUseCase
from src.modules.movements.application.use_cases.delete_movement import DeleteMovementUseCase
from src.modules.movements.application.use_cases.list_movements import ListMovementsUseCase
from src.modules.movements.application.use_cases.summarize_movements import (
    SummarizeMovementsUseCase,
)
from src.modules.movements.application.use_cases.update_movement import UpdateMovementUseCase
from src.shared.adapters.inbound.http.dependencies import CallerContext, get_caller

router = APIRouter(prefix="/movements", tags=["movements"])


def _depends_create_use_case() -> CreateMovementUseCase:
    from src.core.di.container import get_container

    return get_container().create_movement_use_case


def _depends_list_use_case() -> ListMovementsUseCase:
    from src.core.di.container import get_container

    return get_container().list_movements_use_case


def _depends_summarize_use_case() -> SummarizeMovementsUseCase:
    from src.core.di.container import get_container

    return get_container().summarize_movements_use_case


def _depends_update_use_case() -> UpdateMovementUseCase:
    from src.core.di.container import get_container

    return get_container().update_movement_use_case


def _depends_delete_use_case() -> DeleteMovementUseCase:
    from src.core.di.container import get_container

    return get_container().delete_movement_use_case


@router.get("", response_model=MovementsListResponse)
async def list_movements(
    date_from: str | None = Query(default=None, alias="from"),
    date_to: str | None = Query(default=None, alias="to"),
    type: str | None = Query(default=None),
    source_id: str | None = Query(default=None, alias="source"),
    category_id: str | None = Query(default=None, alias="category"),
    pocket_id: str | None = Query(default=None, alias="pocket"),
    counted_in: str | None = Query(default=None, min_length=7, max_length=7),
    limit: int = Query(default=100, ge=1, le=1000),
    caller: CallerContext = Depends(get_caller),
    use_case: ListMovementsUseCase = Depends(_depends_list_use_case),
) -> MovementsListResponse:
    output = await use_case.execute(
        ListMovementsInputDTO(
            user_id=caller.user_id,
            date_from=date_from,
            date_to=date_to,
            type=type,
            source_id=source_id,
            category_id=category_id,
            pocket_id=pocket_id,
            counted_in=counted_in,
            limit=limit,
        )
    )
    return MovementsListResponse(**output.model_dump())


@router.get("/summary", response_model=MovementSummaryResponse)
async def summarize_movements(
    date_from: str = Query(alias="from"),
    date_to: str = Query(alias="to"),
    caller: CallerContext = Depends(get_caller),
    use_case: SummarizeMovementsUseCase = Depends(_depends_summarize_use_case),
) -> MovementSummaryResponse:
    """What a period added up to, aggregated by the store in two queries."""
    output = await use_case.execute(
        SummarizeMovementsInputDTO(user_id=caller.user_id, date_from=date_from, date_to=date_to)
    )
    return MovementSummaryResponse(**output.model_dump())


@router.post("", status_code=status.HTTP_201_CREATED, response_model=MovementResponse)
async def create_movement(
    body: CreateMovementRequest,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    caller: CallerContext = Depends(get_caller),
    use_case: CreateMovementUseCase = Depends(_depends_create_use_case),
) -> MovementResponse:
    """Registers the movement and moves the money atomically.

    Sending the same `Idempotency-Key` twice returns the original movement instead
    of creating a second one — a double tap on "save" must not cost money twice.
    """
    output = await use_case.execute(
        CreateMovementInputDTO(
            user_id=caller.user_id,
            currency=caller.currency,
            type=body.type,
            description=body.description,
            amount=body.amount,
            source_type=body.source_type,
            source_id=body.source_id,
            destination_type=body.destination_type,
            destination_id=body.destination_id,
            category_id=body.category_id,
            pocket_id=body.pocket_id,
            counts_in=body.counts_in,
            occurred_on=body.occurred_on,
            captured_via=body.captured_via,
            idempotency_key=idempotency_key,
        )
    )
    return MovementResponse(**output.model_dump())


@router.patch("/{movement_id}", response_model=MovementResponse)
async def update_movement(
    movement_id: str,
    body: UpdateMovementRequest,
    caller: CallerContext = Depends(get_caller),
    use_case: UpdateMovementUseCase = Depends(_depends_update_use_case),
) -> MovementResponse:
    """Edits the movement and re-settles what it had moved, atomically."""
    output = await use_case.execute(
        UpdateMovementInputDTO(
            user_id=caller.user_id,
            movement_id=movement_id,
            description=body.description,
            amount=body.amount,
            source_type=body.source_type,
            source_id=body.source_id,
            destination_type=body.destination_type,
            destination_id=body.destination_id,
            category_id=body.category_id,
            pocket_id=body.pocket_id,
            clear_pocket="pocket_id" in body.model_fields_set and body.pocket_id is None,
            counts_in=body.counts_in,
            clear_counts_in="counts_in" in body.model_fields_set and body.counts_in is None,
            occurred_on=body.occurred_on,
        )
    )
    return MovementResponse(**output.model_dump())


@router.delete("/{movement_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_movement(
    movement_id: str,
    caller: CallerContext = Depends(get_caller),
    use_case: DeleteMovementUseCase = Depends(_depends_delete_use_case),
) -> None:
    """Removes the movement and gives back the money it had moved."""
    await use_case.execute(DeleteMovementInputDTO(user_id=caller.user_id, movement_id=movement_id))
