from uuid import UUID

from pydantic import BaseModel


class CreatePocketInputDTO(BaseModel):
    user_id: UUID
    account_id: str
    name: str
    amount: int = 0


class UpdatePocketInputDTO(BaseModel):
    """`move` is signed: positive takes money from the account's free into the pocket,
    negative gives it back. `None` (or `0`) is a rename only."""

    user_id: UUID
    pocket_id: str
    name: str | None = None
    move: int | None = None


class DeletePocketInputDTO(BaseModel):
    user_id: UUID
    pocket_id: str
