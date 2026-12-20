from uuid import UUID

from src.modules.auth.application.ports.auth_repository import AuthRepository
from src.shared.domain.timezones import DEFAULT_TIMEZONE


class AuthTimezoneReader:
    """`TimezoneReader` over the auth module: the zone is part of the account."""

    def __init__(self, auth_repository: AuthRepository) -> None:
        self._auth_repository = auth_repository

    async def timezone_of(self, user_id: UUID) -> str:
        user = await self._auth_repository.find_by_id(user_id)
        return user.preferences.effective_timezone if user else DEFAULT_TIMEZONE
