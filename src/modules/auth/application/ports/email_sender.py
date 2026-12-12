from typing import Protocol


class EmailSender(Protocol):
    """Outbound port: delivers transactional emails.

    `language` is the recipient's app language; adapters fall back to Spanish for
    anything they do not translate. Delivery failures raise `EmailDeliveryError`.
    """

    async def send_verification_code(self, email: str, code: str, language: str = "es") -> None: ...

    async def send_password_reset_code(
        self, email: str, code: str, language: str = "es"
    ) -> None: ...
