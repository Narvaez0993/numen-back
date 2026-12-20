"""The monthly sweep: every user gets last month's Corte, one at a time, when the
month closes WHERE THEY ARE (see `sweep_schedule`).

The Corte is composed from templates (zero AI), so the sweep costs reads, not
tokens. One user failing never stops the rest.
"""

import logging
from dataclasses import dataclass

from src.modules.assistant.application.ports.users_reader import UsersReader
from src.modules.assistant.application.services.sweep_schedule import monthly_period_due
from src.modules.assistant.application.use_cases.compose_monthly_summary import (
    ComposeMonthlySummaryUseCase,
)
from src.shared.application.ports.clock import Clock

logger = logging.getLogger(__name__)


@dataclass
class RunMonthlySummariesUseCase:
    users_reader: UsersReader
    compose: ComposeMonthlySummaryUseCase
    clock: Clock

    async def execute(self, *, catch_up: bool = False) -> dict[str, int]:
        """`catch_up` takes everyone whose month already closed, not only those in
        the hours right after it: the backfill for a deploy or an outage."""
        now = self.clock.now()
        generated = skipped = failed = 0
        for user in await self.users_reader.list_users():
            period = monthly_period_due(now, user.timezone, catch_up=catch_up)
            if period is None:
                continue  # not their hour: not even counted as skipped
            try:
                output_id = await self.compose.execute(user, period)
            except Exception:
                failed += 1
                logger.exception(
                    "monthly_summary_failed",
                    extra={"user_id": str(user.user_id), "period": period},
                )
                continue
            if output_id is None:
                skipped += 1
            else:
                generated += 1
        return {"generated": generated, "skipped": skipped, "failed": failed}
