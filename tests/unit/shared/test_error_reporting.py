from typing import Any

import pytest

from src.core.error_reporting import init_error_reporting
from src.shared.adapters.outbound.config.settings import Settings


def test_no_dsn_leaves_sentry_off(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[dict[str, Any]] = []
    monkeypatch.setattr("sentry_sdk.init", lambda **kwargs: calls.append(kwargs))

    init_error_reporting(Settings(sentry_dsn=""))

    assert calls == []


def test_dsn_starts_sentry_once_with_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[dict[str, Any]] = []
    monkeypatch.setattr("sentry_sdk.init", lambda **kwargs: calls.append(kwargs))

    init_error_reporting(Settings(sentry_dsn="https://key@sentry.example/1", app_env="production"))

    assert len(calls) == 1
    assert calls[0]["dsn"] == "https://key@sentry.example/1"
    assert calls[0]["environment"] == "production"
    assert calls[0]["send_default_pii"] is False
    assert calls[0]["traces_sample_rate"] == 0.0
