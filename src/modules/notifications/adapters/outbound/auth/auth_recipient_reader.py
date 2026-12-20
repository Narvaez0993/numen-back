from uuid import UUID

from src.modules.auth.application.ports.auth_repository import AuthRepository
from src.modules.notifications.application.ports.recipient_reader import Recipient


class AuthRecipientReader:
    """`RecipientReader` over the auth module: the language and currency a person
    chose are part of their account."""

    def __init__(self, auth_repository: AuthRepository) -> None:
        self._auth_repository = auth_repository

    async def find(self, user_id: UUID) -> Recipient | None:
        user = await self._auth_repository.find_by_id(user_id)
        if user is None:
            return None
        return Recipient(
            language=user.preferences.language,
            currency=user.preferences.currency,
            timezone=user.preferences.timezone,
        )
