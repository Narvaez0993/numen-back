"""El Corte's monthly sweep, as an inbound adapter driven by the clock.

Two entry points over the same use case:

- `run_monthly_summaries` runs every hour and composes only for the people whose
  month just closed where they are (1:00 a.m. on their 1st);
- `run_monthly_summaries_catch_up` runs at worker start and once a day, and takes
  anyone whose month already closed and still has no Corte — the backfill after a
  deploy or an outage.

Generation is idempotent (unique index per user/kind/period + skip), so the two
overlapping never double-writes.
"""

import logging
from typing import Any

logger = logging.getLogger(__name__)


async def run_monthly_summaries(ctx: dict[str, Any]) -> dict[str, int]:
    """ARQ entry point. `ctx["container"]` is wired in `workers.startup`."""
    container = ctx["container"]

    counts: dict[str, int] = await container.run_monthly_summaries_use_case.execute()

    logger.info("monthly_summaries_run", extra=counts)
    return counts


async def run_monthly_summaries_catch_up(ctx: dict[str, Any]) -> dict[str, int]:
    container = ctx["container"]

    counts: dict[str, int] = await container.run_monthly_summaries_use_case.execute(catch_up=True)

    logger.info("monthly_summaries_catch_up_run", extra=counts)
    return counts
