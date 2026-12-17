import json
import time
from typing import Any

import httpx
import jwt
from structlog import get_logger

from src.modules.notifications.adapters.outbound.push.logging_push_sender import (
    LoggingPushSender,
)
from src.modules.notifications.application.ports.push_sender import PushOutcome, PushSender
from src.modules.notifications.domain.reminder_message import ReminderMessage

_logger = get_logger(__name__)

_TOKEN_URL = "https://oauth2.googleapis.com/token"
_SCOPE = "https://www.googleapis.com/auth/firebase.messaging"
_SEND_URL = "https://fcm.googleapis.com/v1/projects/{project_id}/messages:send"
_GRANT_TYPE = "urn:ietf:params:oauth:grant-type:jwt-bearer"
_ASSERTION_TTL_SECONDS = 3600
# Renew a little early so a token never expires between the check and the send.
_EXPIRY_MARGIN_SECONDS = 60
_TIMEOUT_SECONDS = 10.0
_LOGGED_BODY_CHARS = 200
# Where a tap on the reminder lands in the app.
_ROUTE = "subscriptions"


class FcmPushSender:
    """`PushSender` over Firebase Cloud Messaging (HTTP v1).

    Google wants an OAuth access token, obtained by signing a short-lived JWT with
    the service account's private key and trading it in. That token is good for an
    hour, so it is kept and reused until shortly before it runs out.

    Nothing here raises: a network error or an unexpected answer is `failed`, and a
    token Google says is gone for good is `unregistered`. Neither the key, the access
    token nor the device token is ever logged.
    """

    def __init__(
        self,
        service_account_json: str,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        account = json.loads(service_account_json)
        self._client_email: str = account["client_email"]
        self._private_key: str = account["private_key"]
        self._send_url = _SEND_URL.format(project_id=account["project_id"])
        self._transport = transport
        self._access_token: str | None = None
        self._expires_at = 0.0

    async def send(self, token: str, message: ReminderMessage) -> PushOutcome:
        try:
            async with httpx.AsyncClient(
                transport=self._transport, timeout=_TIMEOUT_SECONDS
            ) as client:
                access_token = await self._token(client)
                response = await client.post(
                    self._send_url,
                    headers={"Authorization": f"Bearer {access_token}"},
                    json=self._payload(token, message),
                )
        except (httpx.HTTPError, jwt.PyJWTError, KeyError, ValueError) as error:
            _logger.warning("push_delivery_error", error=type(error).__name__)
            return "failed"

        if response.is_success:
            return "sent"
        if _is_dead_token(response):
            return "unregistered"
        if response.status_code == httpx.codes.UNAUTHORIZED:
            # The cached credential was rejected: get a fresh one next time.
            self._access_token = None
        _logger.warning(
            "push_delivery_rejected",
            status=response.status_code,
            body=response.text[:_LOGGED_BODY_CHARS],
        )
        return "failed"

    async def _token(self, client: httpx.AsyncClient) -> str:
        now = time.time()
        if self._access_token is not None and now < self._expires_at - _EXPIRY_MARGIN_SECONDS:
            return self._access_token

        issued_at = int(now)
        assertion = jwt.encode(
            {
                "iss": self._client_email,
                "scope": _SCOPE,
                "aud": _TOKEN_URL,
                "iat": issued_at,
                "exp": issued_at + _ASSERTION_TTL_SECONDS,
            },
            self._private_key,
            algorithm="RS256",
        )
        response = await client.post(
            _TOKEN_URL, data={"grant_type": _GRANT_TYPE, "assertion": assertion}
        )
        response.raise_for_status()
        granted = response.json()
        self._access_token = str(granted["access_token"])
        self._expires_at = now + float(granted.get("expires_in", _ASSERTION_TTL_SECONDS))
        return self._access_token

    @staticmethod
    def _payload(token: str, message: ReminderMessage) -> dict[str, Any]:
        return {
            "message": {
                "token": token,
                "notification": {"title": message.title, "body": message.body},
                "data": {"route": _ROUTE},
                "android": {"priority": "high"},
            }
        }


def _is_dead_token(response: httpx.Response) -> bool:
    """Whether FCM is saying this device token will never work again."""
    if response.status_code == httpx.codes.NOT_FOUND:
        return True
    try:
        error = response.json().get("error", {})
    except ValueError:
        return False
    if not isinstance(error, dict):
        return False
    codes = {str(error.get("status", ""))}
    details = error.get("details")
    if isinstance(details, list):
        codes |= {str(d.get("errorCode", "")) for d in details if isinstance(d, dict)}
    if "UNREGISTERED" in codes:
        return True
    # INVALID_ARGUMENT also covers a malformed message, which is our fault and not
    # the device's: only the one about the token condemns it.
    return "INVALID_ARGUMENT" in codes and "token" in str(error.get("message", "")).lower()


def build_push_sender(service_account_json: str) -> PushSender:
    """The sender for this environment: Firebase when it is configured, a logger when
    it is not. A service account that cannot be read is treated as not configured, so
    a bad value costs the reminders and not the whole API."""
    if not service_account_json.strip():
        return LoggingPushSender()
    try:
        return FcmPushSender(service_account_json)
    except (ValueError, KeyError, TypeError) as error:
        _logger.error("firebase_service_account_unreadable", error=type(error).__name__)
        return LoggingPushSender()
