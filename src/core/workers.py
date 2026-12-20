"""ARQ worker entry point.

Run with: `uv run arq src.core.workers.WorkerSettings`

Jobs live with the module that owns them (`adapters/inbound/jobs/`), the same way a
router does: the clock is just another way in. This file only registers them.
"""

from typing import Any, ClassVar

from arq import cron
from arq.connections import RedisSettings

from src.core.di.container import get_container
from src.core.documents import ALL_DOCUMENTS
from src.core.error_reporting import init_error_reporting
from src.modules.assistant.adapters.inbound.jobs.run_monthly_summaries import (
    run_monthly_summaries,
    run_monthly_summaries_catch_up,
)
from src.modules.assistant.adapters.inbound.jobs.run_weekly_reviews import (
    run_weekly_reviews,
    run_weekly_reviews_catch_up,
)
from src.modules.notifications.adapters.inbound.jobs.run_payment_reminders import (
    run_payment_reminders,
)
from src.modules.subscriptions.adapters.inbound.jobs.run_subscription_charges import (
    run_subscription_charges,
)
from src.shared.adapters.outbound.config.settings import get_settings
from src.shared.adapters.outbound.logging.setup import configure_logging
from src.shared.adapters.outbound.persistence.mongo import close_mongo_client, init_persistence


async def startup(ctx: dict[str, Any]) -> None:
    settings = get_settings()
    configure_logging(settings.log_level)
    init_error_reporting(settings)
    await init_persistence(settings, ALL_DOCUMENTS)
    ctx["container"] = get_container()


async def shutdown(_ctx: dict[str, Any]) -> None:
    await close_mongo_client()


async def heartbeat(_ctx: dict[str, Any]) -> str:
    """Liveness probe for the worker container."""
    return "ok"


def _redis_settings_from_url(url: str) -> RedisSettings:
    return RedisSettings.from_dsn(url)


class WorkerSettings:
    """ARQ worker config. Add functions + cron jobs as modules expose them."""

    functions: ClassVar[list[Any]] = [
        heartbeat,
        run_subscription_charges,
        run_payment_reminders,
        run_monthly_summaries,
        run_monthly_summaries_catch_up,
        run_weekly_reviews,
        run_weekly_reviews_catch_up,
    ]
    cron_jobs: ClassVar[list[Any]] = [
        # Hourly: the confirmation window is measured in hours, so this is as
        # precise as the feature needs. `run_at_startup` picks up whatever came due
        # while the worker was down (bounded by CATCH_UP_DAYS).
        cron(run_subscription_charges, minute=0, run_at_startup=True),
        # Hourly, because each person's chosen hour falls at a different moment. Not
        # at startup: a restart mid-hour has nothing to catch up on, and the next
        # top of the hour is never far.
        cron(run_payment_reminders, minute=0),
        # Hourly: each person's month closes at a different instant. The sweep only
        # composes for those at 1:00 a.m. of their own 1st (06:00 UTC for Bogotá,
        # exactly when this used to run for everyone). Not at startup: a restart on
        # the 1st would be fine, but the catch-up below is what a restart needs.
        cron(run_monthly_summaries, minute=0, timeout=1800),
        # Hourly too: Monday 2:00 a.m. where each person is (07:00 UTC for Bogotá).
        cron(run_weekly_reviews, minute=0, timeout=1800),
        # The backfill after a deploy or an outage, and a daily safety net: anyone
        # whose month/week already closed and has no output yet. Safe to repeat —
        # generation is idempotent (unique index per user/kind/period + skip).
        cron(
            run_monthly_summaries_catch_up,
            hour=12,
            minute=30,
            timeout=1800,
            run_at_startup=True,
        ),
        cron(
            run_weekly_reviews_catch_up,
            hour=12,
            minute=40,
            timeout=1800,
            run_at_startup=True,
        ),
    ]
    on_startup = startup
    on_shutdown = shutdown
    redis_settings = _redis_settings_from_url(get_settings().redis_url)
