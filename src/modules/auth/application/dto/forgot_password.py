from pydantic import BaseModel


class ForgotPasswordInputDTO(BaseModel):
    email: str
