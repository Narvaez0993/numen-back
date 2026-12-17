from fastapi import APIRouter, Depends, status

from src.modules.notifications.adapters.inbound.http.schemas import (
    NotificationSettingsBody,
    RegisterDeviceRequest,
)
from src.modules.notifications.application.dto.notifications import (
    GetSettingsInputDTO,
    RegisterDeviceInputDTO,
    UnregisterDeviceInputDTO,
    UpdateSettingsInputDTO,
)
from src.modules.notifications.application.use_cases.get_settings import GetSettingsUseCase
from src.modules.notifications.application.use_cases.register_device import (
    RegisterDeviceUseCase,
)
from src.modules.notifications.application.use_cases.unregister_device import (
    UnregisterDeviceUseCase,
)
from src.modules.notifications.application.use_cases.update_settings import (
    UpdateSettingsUseCase,
)
from src.shared.adapters.inbound.http.dependencies import CallerContext, get_caller

router = APIRouter(prefix="/notifications", tags=["notifications"])


def _depends_register_device() -> RegisterDeviceUseCase:
    from src.core.di.container import get_container

    return get_container().register_device_use_case


def _depends_unregister_device() -> UnregisterDeviceUseCase:
    from src.core.di.container import get_container

    return get_container().unregister_device_use_case


def _depends_get_settings() -> GetSettingsUseCase:
    from src.core.di.container import get_container

    return get_container().get_notification_settings_use_case


def _depends_update_settings() -> UpdateSettingsUseCase:
    from src.core.di.container import get_container

    return get_container().update_notification_settings_use_case


@router.put("/devices", status_code=status.HTTP_204_NO_CONTENT)
async def register_device(
    body: RegisterDeviceRequest,
    caller: CallerContext = Depends(get_caller),
    use_case: RegisterDeviceUseCase = Depends(_depends_register_device),
) -> None:
    """Registers this phone for pushes, or refreshes it. Safe to call on every
    launch; a token seen before simply moves to the caller."""
    await use_case.execute(RegisterDeviceInputDTO(user_id=caller.user_id, **body.model_dump()))


@router.delete("/devices/{token}", status_code=status.HTTP_204_NO_CONTENT)
async def unregister_device(
    token: str,
    caller: CallerContext = Depends(get_caller),
    use_case: UnregisterDeviceUseCase = Depends(_depends_unregister_device),
) -> None:
    """Stops pushes to this phone (sign-out). Idempotent, and blind to tokens that
    are not the caller's."""
    await use_case.execute(UnregisterDeviceInputDTO(user_id=caller.user_id, token=token))


@router.get("/settings", response_model=NotificationSettingsBody)
async def get_settings(
    caller: CallerContext = Depends(get_caller),
    use_case: GetSettingsUseCase = Depends(_depends_get_settings),
) -> NotificationSettingsBody:
    """The caller's reminder settings; the defaults (off, 8, the day before) until
    they save their own."""
    output = await use_case.execute(GetSettingsInputDTO(user_id=caller.user_id))
    return NotificationSettingsBody(**output.model_dump())


@router.put("/settings", response_model=NotificationSettingsBody)
async def update_settings(
    body: NotificationSettingsBody,
    caller: CallerContext = Depends(get_caller),
    use_case: UpdateSettingsUseCase = Depends(_depends_update_settings),
) -> NotificationSettingsBody:
    output = await use_case.execute(
        UpdateSettingsInputDTO(user_id=caller.user_id, **body.model_dump())
    )
    return NotificationSettingsBody(**output.model_dump())
