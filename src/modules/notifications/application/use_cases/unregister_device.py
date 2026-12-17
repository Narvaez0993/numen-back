from dataclasses import dataclass

from src.modules.notifications.application.dto.notifications import UnregisterDeviceInputDTO
from src.modules.notifications.application.ports.device_repository import DeviceRepository


@dataclass
class UnregisterDeviceUseCase:
    """Forgets a phone on sign-out. Asking twice, or for a token that is someone
    else's, changes nothing and is not an error."""

    device_repository: DeviceRepository

    async def execute(self, input_dto: UnregisterDeviceInputDTO) -> None:
        await self.device_repository.delete(input_dto.user_id, input_dto.token)
