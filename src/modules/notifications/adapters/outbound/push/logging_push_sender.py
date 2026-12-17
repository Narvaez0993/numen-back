from structlog import get_logger

from src.modules.notifications.application.ports.push_sender import PushOutcome
from src.modules.notifications.domain.reminder_message import ReminderMessage

_logger = get_logger(__name__)


class LoggingPushSender:
    """`PushSender` for environments without Firebase: it says what it would have
    sent and reports success, so the reminder job behaves the same everywhere. The
    token is never logged."""

    async def send(self, token: str, message: ReminderMessage) -> PushOutcome:
        _logger.info("push_not_sent_no_firebase", title=message.title, body=message.body)
        return "sent"
