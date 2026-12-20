"""The weekly review's Monday sweep, as an inbound adapter driven by the clock.

`run_weekly_reviews` runs every hour and composes only for the people whose Monday
just started where they are (2:00 a.m.); `run_weekly_reviews_catch_up` runs at
worker start and once a day for anyone whose week already closed and still has no
review. Idempotent by the same unique index the Corte uses.
"""

import logging
from typing import Any

logger = logging.getLogger(__name__)


async def run_weekly_reviews(ctx: dict[str, Any]) -> dict[str, int]:
    """ARQ entry point. `ctx["container"]` is wired in `workers.startup`."""
    container = ctx["container"]

    counts: dict[str, int] = await container.run_weekly_reviews_use_case.execute()

    logger.info("weekly_reviews_run", extra=counts)
    return counts


async def run_weekly_reviews_catch_up(ctx: dict[str, Any]) -> dict[str, int]:
    container = ctx["container"]

    counts: dict[str, int] = await container.run_weekly_reviews_use_case.execute(catch_up=True)

    logger.info("weekly_reviews_catch_up_run", extra=counts)
    return counts
