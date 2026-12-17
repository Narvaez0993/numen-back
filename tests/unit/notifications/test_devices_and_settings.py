"""Registering a phone and choosing the reminder settings."""

from uuid import uuid4

import pytest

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
from src.modules.notifications.domain.entities.notification_settings import (
    NotificationSettings,
)
from src.modules.notifications.domain.errors import (
    InvalidDeviceError,
    InvalidNotificationSettingsError,
)

from .fakes import FIXED_NOW, FakeDeviceRepository, FakeSettingsRepository, FixedClock

USER = uuid4()
OTHER = uuid4()


def register_input(**over: object) -> RegisterDeviceInputDTO:
    payload: dict[str, object] = {
        "user_id": USER,
        "token": "token-1",
        "platform": "android",
        "utc_offset_minutes": -300,
    }
    payload.update(over)
    return RegisterDeviceInputDTO(**payload)  # type: ignore[arg-type]


async def test_registering_a_phone_remembers_it_with_its_offset() -> None:
    repo = FakeDeviceRepository()

    await RegisterDeviceUseCase(repo, FixedClock()).execute(register_input())

    [stored] = repo.devices
    assert (stored.user_id, stored.token, stored.platform) == (USER, "token-1", "android")
    assert (stored.utc_offset_minutes, stored.registered_at) == (-300, FIXED_NOW)


async def test_registering_again_refreshes_it_instead_of_adding_another() -> None:
    repo = FakeDeviceRepository()
    use_case = RegisterDeviceUseCase(repo, FixedClock())

    await use_case.execute(register_input())
    await use_case.execute(register_input(utc_offset_minutes=60))

    assert [d.utc_offset_minutes for d in repo.devices] == [60]


async def test_a_token_belongs_to_whoever_registered_it_last() -> None:
    repo = FakeDeviceRepository()
    use_case = RegisterDeviceUseCase(repo, FixedClock())

    await use_case.execute(register_input())
    await use_case.execute(register_input(user_id=OTHER, platform="ios"))

    assert [(d.user_id, d.platform) for d in repo.devices] == [(OTHER, "ios")]


@pytest.mark.parametrize(
    "bad",
    [
        {"token": "   "},
        {"token": "x" * 4097},
        {"platform": "web"},
        {"utc_offset_minutes": -721},
        {"utc_offset_minutes": 841},
    ],
)
async def test_a_registration_that_makes_no_sense_is_refused(bad: dict[str, object]) -> None:
    repo = FakeDeviceRepository()

    with pytest.raises(InvalidDeviceError):
        await RegisterDeviceUseCase(repo, FixedClock()).execute(register_input(**bad))
    assert repo.devices == []


async def test_unregistering_is_idempotent_and_blind_to_other_peoples_tokens() -> None:
    repo = FakeDeviceRepository()
    await RegisterDeviceUseCase(repo, FixedClock()).execute(register_input())
    unregister = UnregisterDeviceUseCase(repo)

    await unregister.execute(UnregisterDeviceInputDTO(user_id=OTHER, token="token-1"))
    assert len(repo.devices) == 1

    await unregister.execute(UnregisterDeviceInputDTO(user_id=USER, token="token-1"))
    await unregister.execute(UnregisterDeviceInputDTO(user_id=USER, token="token-1"))
    assert repo.devices == []


async def test_someone_who_never_saved_settings_reads_the_defaults() -> None:
    output = await GetSettingsUseCase(FakeSettingsRepository()).execute(
        GetSettingsInputDTO(user_id=USER)
    )

    assert output.model_dump() == {"enabled": False, "hour": 8, "default_remind": "day_before"}


async def test_saved_settings_are_read_back_and_only_by_their_owner() -> None:
    repo = FakeSettingsRepository()

    saved = await UpdateSettingsUseCase(repo).execute(
        UpdateSettingsInputDTO(user_id=USER, enabled=True, hour=20, default_remind="none")
    )

    expected = {"enabled": True, "hour": 20, "default_remind": "none"}
    assert saved.model_dump() == expected
    mine = await GetSettingsUseCase(repo).execute(GetSettingsInputDTO(user_id=USER))
    theirs = await GetSettingsUseCase(repo).execute(GetSettingsInputDTO(user_id=OTHER))
    assert mine.model_dump() == expected
    assert theirs.enabled is False


async def test_saving_settings_does_not_forget_that_today_was_already_sent() -> None:
    repo = FakeSettingsRepository(
        [NotificationSettings(user_id=USER, enabled=True, last_sent_on="2026-12-16")]
    )

    await UpdateSettingsUseCase(repo).execute(
        UpdateSettingsInputDTO(user_id=USER, enabled=True, hour=9, default_remind="three_days")
    )

    assert repo.by_user[USER].last_sent_on == "2026-12-16"
    assert repo.by_user[USER].hour == 9


@pytest.mark.parametrize(
    "bad", [{"hour": -1}, {"hour": 24}, {"default_remind": "two_days"}, {"default_remind": ""}]
)
async def test_settings_that_make_no_sense_are_refused(bad: dict[str, object]) -> None:
    repo = FakeSettingsRepository()
    payload: dict[str, object] = {
        "user_id": USER,
        "enabled": True,
        "hour": 8,
        "default_remind": "day_before",
        **bad,
    }

    with pytest.raises(InvalidNotificationSettingsError):
        await UpdateSettingsUseCase(repo).execute(UpdateSettingsInputDTO(**payload))  # type: ignore[arg-type]
    assert repo.by_user == {}
