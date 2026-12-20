"""One user's weekly review: read the finished ISO week and today's money, compose,
persist.

Same machinery as the Corte (templates instead of a model, idempotent add) with a
different playlist: six stories, up to three plays, and last week's play echoed back
with its CURRENT state — the accountability. Zero AI, so no action-log row either.
"""

from dataclasses import dataclass
from uuid import uuid4

from src.modules.assistant.application.dto.slides import (
    PAYLOAD_VERSION,
    WEEKLY_PAYLOAD_ADAPTER,
)
from src.modules.assistant.application.ports.accounts_reader import AccountsReader
from src.modules.assistant.application.ports.agent_output_repository import (
    AgentOutputAlreadyExistsError,
    AgentOutputRepository,
)
from src.modules.assistant.application.ports.budgets_reader import BudgetsReader
from src.modules.assistant.application.ports.categories_reader import CategoriesReader
from src.modules.assistant.application.ports.goals_reader import GoalsReader
from src.modules.assistant.application.ports.movements_reader import MovementsReader
from src.modules.assistant.application.ports.subscriptions_reader import SubscriptionsReader
from src.modules.assistant.application.ports.users_reader import UserView
from src.modules.assistant.application.services.story_io import read_expenses, to_play
from src.modules.assistant.application.services.week_rules import money_horizon
from src.modules.assistant.application.services.weekly_composer import (
    WEEKLY_MIN_MOVEMENTS,
    WeeklyFacts,
    compose_weekly,
    pick_weekly_plays,
)
from src.modules.assistant.domain.entities.agent_output import WEEKLY_REVIEW, AgentOutput
from src.modules.assistant.domain.periods import (
    add_days,
    iso_week_bounds,
    month_bounds,
    previous_iso_week_label,
)
from src.shared.application.ports.clock import Clock
from src.shared.domain.timezones import local_today

HISTORY_WEEKS = 8
"""A normal week is the mean of the last eight that had spending."""
WINDOW_DAYS = 90
"""The small-purchase threshold reads the 90 days ending on the week's last day."""
CHARGES_LIMIT = 200


@dataclass
class ComposeWeeklyReviewUseCase:
    outputs: AgentOutputRepository
    movements_reader: MovementsReader
    budgets_reader: BudgetsReader
    goals_reader: GoalsReader
    categories_reader: CategoriesReader
    subscriptions_reader: SubscriptionsReader
    accounts_reader: AccountsReader
    clock: Clock
    treat_slack_fraction: float
    category_caps_free_limit: int

    async def execute(self, user: UserView, period: str) -> str | None:
        if await self.outputs.find_by_period(user.user_id, WEEKLY_REVIEW, period):
            return None

        first, last = iso_week_bounds(period)
        week = await self.movements_reader.summary(user.user_id, first, last)
        if week.count < WEEKLY_MIN_MOVEMENTS:
            return None

        history_days = await self.movements_reader.spend_by_day(
            user.user_id, add_days(first, -7 * HISTORY_WEEKS), add_days(first, -1)
        )
        window = await read_expenses(
            self.movements_reader, user.user_id, add_days(last, -(WINDOW_DAYS - 1)), last
        )

        # Caps and money are read as of TODAY: the week is closed, the month is not.
        today = local_today(self.clock.now(), user.timezone).isoformat()
        month_first, _ = month_bounds(today[:7])
        month_to_date = await self.movements_reader.summary(user.user_id, month_first, today)
        month_rows = await read_expenses(self.movements_reader, user.user_id, month_first, today)
        month_incomes = await self.movements_reader.list(user.user_id, month_first, today, "income")
        until = money_horizon(today, month_incomes)
        charges = await self.subscriptions_reader.upcoming_charges(
            user.user_id, user.currency, today, until, CHARGES_LIMIT
        )
        categories = await self.categories_reader.all(user.user_id)
        budgets = await self.budgets_reader.snapshot(user.user_id, user.currency, today)
        goals = await self.goals_reader.snapshot(user.user_id, user.currency, today)
        accounts = await self.accounts_reader.overview(user.user_id, user.currency)
        previous_review = await self.outputs.find_by_period(
            user.user_id, WEEKLY_REVIEW, previous_iso_week_label(period)
        )

        facts = WeeklyFacts(
            period=period,
            today=today,
            week=week,
            week_rows=tuple(r for r in window if first <= r.occurred_on <= last),
            window=window,
            history_days=history_days,
            month_to_date=month_to_date,
            month_rows=month_rows,
            charges=charges,
            until=until,
            accounts=accounts,
            categories=categories,
            category_names={c.id: c.name for c in categories},
            budgets=budgets,
            goals=goals,
            treat_slack_fraction=self.treat_slack_fraction,
            previous_plays=previous_review.plays if previous_review else (),
            tier=user.tier,
            category_caps_free_limit=self.category_caps_free_limit,
            language=user.language,
            user_key=str(user.user_id),
            currency=user.currency,
        )
        drafts = pick_weekly_plays(facts)
        composition = compose_weekly(facts, [(str(uuid4()), draft) for draft in drafts])
        payload = WEEKLY_PAYLOAD_ADAPTER.validate_python(
            {"version": PAYLOAD_VERSION, "slides": composition.slides}
        )

        output = AgentOutput(
            id=str(uuid4()),
            user_id=user.user_id,
            kind=WEEKLY_REVIEW,
            period=period,
            payload=payload.model_dump(),
            plays=tuple(to_play(p) for p in composition.plays),
            created_at=self.clock.now(),
            read_at=None,
            dismissed_at=None,
        )
        try:
            await self.outputs.add(output)
        except AgentOutputAlreadyExistsError:
            return None
        return output.id
