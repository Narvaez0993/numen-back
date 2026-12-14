import json

import httpx
import pytest

from src.modules.auth.adapters.outbound.email.resend_email_sender import ResendEmailSender
from src.modules.auth.domain.errors import EmailDeliveryError


def _sender(handler: httpx.MockTransport) -> ResendEmailSender:
    return ResendEmailSender(
        api_key="re_test_key",
        email_from="Deshka <hello@deshka.app>",
        code_ttl_minutes=15,
        transport=handler,
    )


@pytest.mark.asyncio
async def test_verification_code_is_posted_to_resend() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={"id": "abc"})

    await _sender(httpx.MockTransport(handler)).send_verification_code(
        "demo@numen.app", "123456", language="en"
    )

    assert len(seen) == 1
    request = seen[0]
    assert request.method == "POST"
    assert str(request.url) == "https://api.resend.com/emails"
    assert request.headers["Authorization"] == "Bearer re_test_key"
    body = json.loads(request.content)
    assert body["from"] == "Deshka <hello@deshka.app>"
    assert body["to"] == ["demo@numen.app"]
    assert body["subject"] == "Your Deshka code: 123456"
    assert "123456" in body["html"]
    assert "123456" in body["text"]


@pytest.mark.asyncio
async def test_password_reset_code_says_what_it_is_for() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(202)

    await _sender(httpx.MockTransport(handler)).send_password_reset_code("demo@numen.app", "555555")

    body = json.loads(seen[0].content)
    assert body["subject"] == "Tu código de Deshka: 555555"
    assert "contraseña" in body["text"]


@pytest.mark.asyncio
async def test_non_2xx_raises_delivery_error() -> None:
    transport = httpx.MockTransport(lambda _r: httpx.Response(422, json={"message": "bad"}))

    with pytest.raises(EmailDeliveryError):
        await _sender(transport).send_verification_code("demo@numen.app", "123456")


@pytest.mark.asyncio
async def test_network_error_raises_delivery_error() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("boom", request=request)

    with pytest.raises(EmailDeliveryError):
        await _sender(httpx.MockTransport(handler)).send_verification_code(
            "demo@numen.app", "123456"
        )
