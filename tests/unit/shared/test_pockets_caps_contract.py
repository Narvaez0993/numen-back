"""The HTTP schemas carry everything the DTOs do — pockets and scoped caps edition.

`response_model` strips any field the schema does not declare, silently (the assistant's
contract test explains how that already shipped once). Every response this feature added
a field to is compared here, so the client can never be the last to hear about one.
"""

from pydantic import BaseModel

from src.modules.accounts.adapters.inbound.http.schemas import (
    AccountOverviewResponse,
    AccountsOverviewResponse,
    PocketResponse,
    UpdatePocketRequest,
)
from src.modules.accounts.application.dto.account import AccountOverviewDTO
from src.modules.accounts.application.dto.accounts_overview import AccountsOverviewOutputDTO
from src.modules.accounts.application.dto.pocket import PocketDTO
from src.modules.budgets.adapters.inbound.http.schemas import (
    AccountCapResponse,
    BudgetResponse,
    BudgetsSnapshotResponse,
    CapResponse,
    CategoryCapResponse,
    PocketCapResponse,
)
from src.modules.budgets.application.dto.budget import BudgetDTO, CapDTO
from src.modules.budgets.application.dto.snapshot import (
    AccountCapDTO,
    BudgetsSnapshotDTO,
    CategoryCapDTO,
    PocketCapDTO,
)
from src.modules.movements.adapters.inbound.http.schemas import (
    MovementResponse,
    UpdateMovementRequest,
)
from src.modules.movements.application.dto.movement import MovementDTO


def _fields(model: type[BaseModel]) -> set[str]:
    return set(model.model_fields)


def test_the_pocket_response_carries_every_dto_field() -> None:
    assert _fields(PocketDTO) == _fields(PocketResponse)


def test_the_overview_carries_the_pockets_and_the_free_money() -> None:
    assert _fields(AccountOverviewDTO) == _fields(AccountOverviewResponse)
    assert _fields(AccountsOverviewOutputDTO) == _fields(AccountsOverviewResponse)
    assert {"pockets", "free"} <= _fields(AccountOverviewResponse)


def test_the_movement_response_carries_the_pocket() -> None:
    assert _fields(MovementDTO) == _fields(MovementResponse)
    assert "pocket_id" in _fields(MovementResponse)


def test_the_cap_responses_carry_every_dto_field() -> None:
    assert _fields(CapDTO) == _fields(CapResponse)
    assert "runs_out_on" in _fields(CapResponse)
    assert _fields(CategoryCapDTO) == _fields(CategoryCapResponse)
    assert _fields(PocketCapDTO) == _fields(PocketCapResponse)
    assert _fields(AccountCapDTO) == _fields(AccountCapResponse)
    assert _fields(BudgetDTO) == _fields(BudgetResponse)


def test_the_snapshot_response_carries_every_dto_field() -> None:
    assert _fields(BudgetsSnapshotDTO) == _fields(BudgetsSnapshotResponse)
    assert {"total_days", "pockets", "accounts"} <= _fields(BudgetsSnapshotResponse)


def test_an_explicit_null_pocket_is_told_apart_from_an_absent_one() -> None:
    """The router turns `pocket_id: null` into `clear_pocket`; absent keeps the pocket."""
    cleared = UpdateMovementRequest.model_validate({"pocket_id": None})
    untouched = UpdateMovementRequest.model_validate({"description": "x"})

    assert "pocket_id" in cleared.model_fields_set
    assert cleared.pocket_id is None
    assert "pocket_id" not in untouched.model_fields_set


def test_moving_money_out_of_a_pocket_is_a_negative_move() -> None:
    assert UpdatePocketRequest.model_validate({"move": -5_000}).move == -5_000
