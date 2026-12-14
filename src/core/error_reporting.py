import sentry_sdk

from src.shared.adapters.outbound.config.settings import Settings


def init_error_reporting(settings: Settings) -> None:
    """Start Sentry when a DSN is configured; otherwise do nothing.

    No PII and no tracing: the goal is to hear about unhandled errors, nothing more.
    """
    if not settings.sentry_dsn:
        return
    sentry_sdk.init(
        dsn=settings.sentry_dsn,
        environment=settings.app_env,
        send_default_pii=False,
        traces_sample_rate=0.0,
    )
