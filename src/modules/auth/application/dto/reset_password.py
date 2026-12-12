from pydantic import BaseModel


class ResetPasswordInputDTO(BaseModel):
    email: str
    code: str
    new_password: str
