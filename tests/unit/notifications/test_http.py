"""The notifications endpoints, in-process: the real router and exception handlers
over fake repositories, so status codes and JSON shapes are the real ones."""

from collections.abc import Iterator
from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from src.modules.notifications.adapters.inbound.http import routers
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
from src.shared.adapters.inbound.http.exception_handlers import register_exception_handlers

from .fakes import FakeDeviceRepository, FakeSettingsRepository, FixedClock

USER = uuid4()
OTHER = uuid4()
DEVICE = {"token": "fcm:token_1-abc", "platform": "android", "utc_offset_minutes": -300}
SETTINGS = {"enabled": True, "hour": 7, "default_remind": "three_days"}


class Api:
    def __init__(self) -> None:
        self.devices = FakeDeviceRepository()
        self.settings = FakeSettingsRepository()
        self.caller = USER
        app = FastAPI()
        register_exception_handlers(app)
        app.include_router(routers.router)
        app.dependency_overrides.update(
            {
                get_caller: lambda: CallerContext(
                    user_id=self.caller, tier="free", currency="COP", objective=None
                ),
                routers._depends_register_device: lambda: RegisterDeviceUseCase(
                    self.devices, FixedClock()
                ),
                routers._depends_unregister_device: lambda: UnregisterDeviceUseCase(self.devices),
                routers._depends_get_settings: lambda: GetSettingsUseCase(self.settings),
                routers._depends_update_settings: lambda: UpdateSettingsUseCase(self.settings),
            }
        )
        self.app = app
        self.client = TestClient(app)


@pytest.fixture
def api() -> Iterator[Api]:
    api = Api()
    with api.client:
        yield api


def test_registering_a_device_answers_204_and_stores_it(api: Api) -> None:
    response = api.client.put("/notifications/devices", json=DEVICE)

    assert response.status_code == 204
    assert response.content == b""
    assert [(d.user_id, d.token, d.utc_offset_minutes) for d in api.devices.devices] == [
        (USER, "fcm:token_1-abc", -300)
    ]

    # Again, from another account: the token moves, it is not duplicated.
    api.caller = OTHER
    assert api.client.put("/notifications/devices", json=DEVICE).status_code == 204
    assert [d.user_id for d in api.devices.devices] == [OTHER]


@pytest.mark.parametrize(
    "bad",
    [
        {"token": ""},
        {"token": "x" * 4097},
        {"platform": "web"},
        {"utc_offset_minutes": -721},
        {"utc_offset_minutes": 841},
        {"utc_offset_minutes": None},
    ],
)
def test_a_device_body_that_makes_no_sense_is_422(api: Api, bad: dict[str, object]) -> None:
    response = api.client.put("/notifications/devices", json={**DEVICE, **bad})

    assert response.status_code == 422
    assert api.devices.devices == []


def test_deleting_a_device_is_204_every_time_and_only_touches_the_callers(api: Api) -> None:
    api.client.put("/notifications/devices", json=DEVICE)

    api.caller = OTHER
    assert api.client.delete("/notifications/devices/fcm:token_1-abc").status_code == 204
    assert len(api.devices.devices) == 1

    api.caller = USER
    assert api.client.delete("/notifications/devices/fcm:token_1-abc").status_code == 204
    assert api.client.delete("/notifications/devices/fcm:token_1-abc").status_code == 204
    assert api.devices.devices == []


def test_settings_start_at_the_defaults(api: Api) -> None:
    response = api.client.get("/notifications/settings")

    assert response.status_code == 200
    assert response.json() == {"enabled": False, "hour": 8, "default_remind": "day_before"}


def test_saving_settings_returns_them_and_they_are_read_back(api: Api) -> None:
    saved = api.client.put("/notifications/settings", json=SETTINGS)

    assert saved.status_code == 200
    assert saved.json() == SETTINGS
    assert api.client.get("/notifications/settings").json() == SETTINGS

    # `none` is a valid default: new subscriptions start without advance notice.
    quiet = api.client.put("/notifications/settings", json={**SETTINGS, "default_remind": "none"})
    assert quiet.json()["default_remind"] == "none"


@pytest.mark.parametrize(
    "bad",
    [{"hour": 24}, {"hour": -1}, {"default_remind": "two_days"}, {"enabled": None}],
)
def test_settings_that_make_no_sense_are_422(api: Api, bad: dict[str, object]) -> None:
    response = api.client.put("/notifications/settings", json={**SETTINGS, **bad})

    assert response.status_code == 422
    assert api.settings.by_user == {}


def test_without_a_token_every_endpoint_is_401() -> None:
    app = FastAPI()
    register_exception_handlers(app)
    app.include_router(routers.router)
    client = TestClient(app)

    assert client.get("/notifications/settings").status_code == 401
    assert client.put("/notifications/settings", json=SETTINGS).status_code == 401
    assert client.put("/notifications/devices", json=DEVICE).status_code == 401
    assert client.delete("/notifications/devices/abc").status_code == 401
