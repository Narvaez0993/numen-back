from dataclasses import dataclass

from src.modules.notifications.application.dto.notifications import RegisterDeviceInputDTO
from src.modules.notifications.application.ports.device_repository import DeviceRepository
from src.modules.notifications.domain.entities.device import Device
from src.modules.notifications.domain.validation import (
    ensure_platform,
    ensure_token,
    ensure_utc_offset,
)
from src.shared.application.ports.clock import Clock


@dataclass
class RegisterDeviceUseCase:
    """Remembers a phone, or refreshes it. The app calls this every time it opens, so
    the offset follows the person when they travel and the token when it rotates."""

    device_repository: DeviceRepository
    clock: Clock

    async def execute(self, input_dto: RegisterDeviceInputDTO) -> None:
        await self.device_repository.upsert(
            Device(
                token=ensure_token(input_dto.token),
                user_id=input_dto.user_id,
                platform=ensure_platform(input_dto.platform),
                utc_offset_minutes=ensure_utc_offset(input_dto.utc_offset_minutes),
                registered_at=self.clock.now(),
            )
        )
