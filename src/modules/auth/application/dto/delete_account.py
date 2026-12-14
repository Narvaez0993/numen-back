from uuid import UUID

from pydantic import BaseModel


class DeleteAccountInputDTO(BaseModel):
    user_id: UUID
    password: str
