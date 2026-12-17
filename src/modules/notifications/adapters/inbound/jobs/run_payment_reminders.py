"""Payment reminders, as an inbound adapter driven by the clock.

Runs at the top of every hour because "8 in the morning" happens at a different
moment for each person: every pass reminds only those whose chosen hour it is right
now, where they are. A missed or repeated run is harmless: each person is marked
with the day of their last reminder.
"""

import logging
from typing import Any

logger = logging.getLogger(__name__)


async def run_payment_reminders(ctx: dict[str, Any]) -> dict[str, int]:
    """ARQ entry point. `ctx["container"]` is wired in `workers.startup`."""
    container = ctx["container"]

    counts: dict[str, int] = await container.send_payment_reminders_use_case.execute()

    logger.info("payment_reminders_run", extra=counts)
    return counts
