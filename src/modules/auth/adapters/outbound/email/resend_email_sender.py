import httpx
from structlog import get_logger

from src.modules.auth.adapters.outbound.email.email_content import (
    EmailContent,
    Purpose,
    build_code_email,
)
from src.modules.auth.domain.errors import EmailDeliveryError

_logger = get_logger(__name__)

_RESEND_URL = "https://api.resend.com/emails"
_TIMEOUT_SECONDS = 10.0
_LOGGED_BODY_CHARS = 200


class ResendEmailSender:
    """`EmailSender` that delivers through the Resend HTTP API.

    Any network failure or non-2xx answer becomes `EmailDeliveryError`, so the use
    case can release the resend cooldown and the app can offer a retry. The API key
    is never logged; a failed answer is logged by status and a short body prefix.
    """

    def __init__(
        self,
        api_key: str,
        email_from: str,
        code_ttl_minutes: int,
        assets_url: str = "",
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._api_key = api_key
        self._email_from = email_from
        self._code_ttl_minutes = code_ttl_minutes
        self._assets_url = assets_url
        self._transport = transport

    async def send_verification_code(self, email: str, code: str, language: str = "es") -> None:
        await self._send(email, "verify_email", code, language)

    async def send_password_reset_code(self, email: str, code: str, language: str = "es") -> None:
        await self._send(email, "reset_password", code, language)

    async def _send(self, email: str, purpose: Purpose, code: str, language: str) -> None:
        content = build_code_email(
            purpose, code, language, self._code_ttl_minutes, self._assets_url
        )
        try:
            async with httpx.AsyncClient(
                transport=self._transport, timeout=_TIMEOUT_SECONDS
            ) as client:
                response = await client.post(
                    _RESEND_URL,
                    headers={"Authorization": f"Bearer {self._api_key}"},
                    json=self._payload(email, content),
                )
        except httpx.HTTPError as error:
            _logger.warning("email_delivery_network_error", error=type(error).__name__)
            raise EmailDeliveryError() from error

        if not response.is_success:
            _logger.warning(
                "email_delivery_rejected",
                status=response.status_code,
                body=response.text[:_LOGGED_BODY_CHARS],
            )
            raise EmailDeliveryError()

    def _payload(self, email: str, content: EmailContent) -> dict[str, object]:
        return {
            "from": self._email_from,
            "to": [email],
            "subject": content.subject,
            "html": content.html,
            "text": content.text,
        }
