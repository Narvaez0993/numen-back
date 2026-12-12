from structlog import get_logger

_logger = get_logger(__name__)


class LoggingEmailSender:
    """`EmailSender` for local development and tests: logs instead of sending.

    Used whenever no provider key is configured, so a developer reads the code in
    the log and nothing leaves the machine.
    """

    async def send_verification_code(self, email: str, code: str, language: str = "es") -> None:
        _logger.info("verification_code_issued", email=email, code=code)

    async def send_password_reset_code(self, email: str, code: str, language: str = "es") -> None:
        _logger.info("password_reset_code_issued", email=email, code=code)
