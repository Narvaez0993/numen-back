"""The Firebase adapter against a fake Google, and the sender used without it."""

import json
from typing import Any
from urllib.parse import parse_qs

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from src.modules.notifications.adapters.outbound.push.fcm_push_sender import (
    FcmPushSender,
    build_push_sender,
)
from src.modules.notifications.adapters.outbound.push.logging_push_sender import (
    LoggingPushSender,
)
from src.modules.notifications.domain.reminder_message import ReminderMessage

MESSAGE = ReminderMessage(title="Mañana se paga Netflix", body="$89.900")
TOKEN_URL = "https://oauth2.googleapis.com/token"
SEND_URL = "https://fcm.googleapis.com/v1/projects/deshka-test/messages:send"


@pytest.fixture(scope="module")
def key() -> rsa.RSAPrivateKey:
    """A throwaway key: nothing here ever leaves the process."""
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


@pytest.fixture(scope="module")
def service_account(key: rsa.RSAPrivateKey) -> str:
    pem = key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    ).decode()
    return json.dumps(
        {
            "type": "service_account",
            "project_id": "deshka-test",
            "client_email": "push@deshka-test.iam.gserviceaccount.com",
            "private_key": pem,
        }
    )


class FakeGoogle:
    """Grants a token and answers the send with whatever the test queued."""

    def __init__(self, send: httpx.Response | None = None, expires_in: int = 3600) -> None:
        self.send_response = send or httpx.Response(200, json={"name": "projects/x/messages/1"})
        self.expires_in = expires_in
        self.requests: list[httpx.Request] = []
        self.grants = 0

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if str(request.url) == TOKEN_URL:
            self.grants += 1
            return httpx.Response(
                200,
                json={"access_token": f"access-{self.grants}", "expires_in": self.expires_in},
            )
        return self.send_response

    @property
    def sends(self) -> list[httpx.Request]:
        return [r for r in self.requests if str(r.url) != TOKEN_URL]


def sender(service_account: str, google: FakeGoogle) -> FcmPushSender:
    return FcmPushSender(service_account, transport=httpx.MockTransport(google))


def fcm_error(status_code: int, status: str, message: str, code: str | None = None) -> Any:
    error: dict[str, Any] = {"code": status_code, "status": status, "message": message}
    if code:
        error["details"] = [
            {"@type": "type.googleapis.com/google.firebase.fcm.v1.FcmError", "errorCode": code}
        ]
    return httpx.Response(status_code, json={"error": error})


async def test_it_trades_a_signed_assertion_for_a_token_and_sends_the_message(
    service_account: str, key: rsa.RSAPrivateKey
) -> None:
    google = FakeGoogle()

    outcome = await sender(service_account, google).send("device-token", MESSAGE)

    assert outcome == "sent"
    exchange, send = google.requests
    assert str(exchange.url) == TOKEN_URL
    form = parse_qs(exchange.content.decode())
    assert form["grant_type"] == ["urn:ietf:params:oauth:grant-type:jwt-bearer"]
    claims = jwt.decode(
        form["assertion"][0], key.public_key(), algorithms=["RS256"], audience=TOKEN_URL
    )
    assert claims["iss"] == "push@deshka-test.iam.gserviceaccount.com"
    assert claims["scope"] == "https://www.googleapis.com/auth/firebase.messaging"
    assert claims["exp"] - claims["iat"] == 3600

    assert str(send.url) == SEND_URL
    assert send.headers["Authorization"] == "Bearer access-1"
    assert json.loads(send.content) == {
        "message": {
            "token": "device-token",
            "notification": {"title": "Mañana se paga Netflix", "body": "$89.900"},
            "data": {"route": "subscriptions"},
            "android": {"priority": "high"},
        }
    }


async def test_the_access_token_is_reused_while_it_is_good(service_account: str) -> None:
    google = FakeGoogle()
    fcm = sender(service_account, google)

    await fcm.send("a", MESSAGE)
    await fcm.send("b", MESSAGE)

    assert google.grants == 1
    assert [r.headers["Authorization"] for r in google.sends] == ["Bearer access-1"] * 2


async def test_a_token_about_to_expire_is_renewed(service_account: str) -> None:
    google = FakeGoogle(expires_in=30)
    fcm = sender(service_account, google)

    await fcm.send("a", MESSAGE)
    await fcm.send("b", MESSAGE)

    assert google.grants == 2
    assert google.sends[1].headers["Authorization"] == "Bearer access-2"


@pytest.mark.parametrize(
    "response",
    [
        fcm_error(404, "NOT_FOUND", "Requested entity was not found.", "UNREGISTERED"),
        fcm_error(404, "NOT_FOUND", "Requested entity was not found."),
        fcm_error(410, "UNREGISTERED", "gone", "UNREGISTERED"),
        fcm_error(
            400,
            "INVALID_ARGUMENT",
            "The registration token is not a valid FCM registration token",
            "INVALID_ARGUMENT",
        ),
    ],
)
async def test_a_token_google_gave_up_on_is_reported_as_unregistered(
    service_account: str, response: httpx.Response
) -> None:
    assert await sender(service_account, FakeGoogle(response)).send("x", MESSAGE) == "unregistered"


@pytest.mark.parametrize(
    "response",
    [
        # A malformed message is our mistake: the device must not pay for it.
        fcm_error(400, "INVALID_ARGUMENT", "Invalid value at 'message.data'", "INVALID_ARGUMENT"),
        fcm_error(429, "RESOURCE_EXHAUSTED", "Quota exceeded", "QUOTA_EXCEEDED"),
        fcm_error(503, "UNAVAILABLE", "The service is currently unavailable.", "UNAVAILABLE"),
        httpx.Response(500, text="<html>oops</html>"),
    ],
)
async def test_anything_else_is_a_failure_that_keeps_the_device(
    service_account: str, response: httpx.Response
) -> None:
    assert await sender(service_account, FakeGoogle(response)).send("x", MESSAGE) == "failed"


async def test_a_rejected_credential_is_dropped_so_the_next_send_gets_a_new_one(
    service_account: str,
) -> None:
    google = FakeGoogle(fcm_error(401, "UNAUTHENTICATED", "Invalid credentials"))
    fcm = sender(service_account, google)

    assert await fcm.send("x", MESSAGE) == "failed"
    google.send_response = httpx.Response(200, json={})
    assert await fcm.send("x", MESSAGE) == "sent"
    assert google.grants == 2


async def test_a_network_error_or_a_refused_exchange_never_raises(service_account: str) -> None:
    def down(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("no route", request=request)

    def refused(request: httpx.Request) -> httpx.Response:
        return httpx.Response(400, json={"error": "invalid_grant"})

    for handler in (down, refused):
        fcm = FcmPushSender(service_account, transport=httpx.MockTransport(handler))
        assert await fcm.send("x", MESSAGE) == "failed"


async def test_without_firebase_the_sender_only_logs_and_reports_success() -> None:
    for empty in ("", "   "):
        noop = build_push_sender(empty)
        assert isinstance(noop, LoggingPushSender)
        assert await noop.send("x", MESSAGE) == "sent"


def test_with_a_service_account_the_real_sender_is_wired(service_account: str) -> None:
    assert isinstance(build_push_sender(service_account), FcmPushSender)


@pytest.mark.parametrize("unreadable", ["not json", "[]", '{"project_id": "only-this"}'])
def test_a_service_account_that_cannot_be_read_falls_back_to_logging(unreadable: str) -> None:
    assert isinstance(build_push_sender(unreadable), LoggingPushSender)
