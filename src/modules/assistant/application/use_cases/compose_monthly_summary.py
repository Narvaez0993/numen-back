"""One user's Corte: read the closed month and the months around it, compose, persist.

Zero AI: every number comes from a reader and every sentence from `story_texts`, so
a Corte costs no tokens, never waits on a provider and writes no action-log row.
The payload is validated against the v2 union before it is stored — a Corte that
does not match the contract never reaches the client.
"""

from dataclasses import dataclass
from uuid import uuid4

from src.modules.assistant.application.dto.slides import (
    MONTHLY_PAYLOAD_ADAPTER,
    PAYLOAD_VERSION,
)
from src.modules.assistant.application.ports.accounts_reader import AccountsReader
from src.modules.assistant.application.ports.agent_output_repository import (
    AgentOutputAlreadyExistsError,
    AgentOutputRepository,
)
from src.modules.assistant.application.ports.budgets_reader import BudgetsReader
from src.modules.assistant.application.ports.categories_reader import CategoriesReader
from src.modules.assistant.application.ports.goals_reader import GoalsReader
from src.modules.assistant.application.ports.movements_reader import (
    DaySpendView,
    MovementsReader,
)
from src.modules.assistant.application.ports.subscriptions_reader import (
    SubscriptionsReader,
    with_amount,
)
from src.modules.assistant.application.ports.users_reader import UserView
from src.modules.assistant.application.services.corte_composer import (
    CORTE_MIN_MOVEMENTS,
    LINE_MONTHS,
    CorteFacts,
    compose_corte,
    pick_monthly_play,
)
from src.modules.assistant.application.services.story_io import read_expenses, to_play
from src.modules.assistant.domain.entities.agent_output import MONTHLY_SUMMARY, AgentOutput
from src.modules.assistant.domain.periods import month_bounds, shift_month
from src.shared.application.ports.clock import Clock

PREVIOUS_MONTHS = 3
"""The months a category's (and the month's) average is measured over."""
WINDOW_MONTHS = 3
"""The months the small-purchase threshold is measured over, this one included."""
NEXT_CHARGES_LIMIT = 100


@dataclass
class ComposeMonthlySummaryUseCase:
    outputs: AgentOutputRepository
    movements_reader: MovementsReader
    budgets_reader: BudgetsReader
    goals_reader: GoalsReader
    categories_reader: CategoriesReader
    subscriptions_reader: SubscriptionsReader
    accounts_reader: AccountsReader
    clock: Clock
    category_caps_free_limit: int

    async def execute(self, user: UserView, period: str) -> str | None:
        """Returns the new output's id, or None when this user skips (already
        generated, or a month too thin to tell)."""
        if await self.outputs.find_by_period(user.user_id, MONTHLY_SUMMARY, period):
            return None

        first, last = month_bounds(period)
        summary = await self.movements_reader.summary(user.user_id, first, last)
        if summary.count < CORTE_MIN_MOVEMENTS:
            return None

        previous_months = tuple(
            [
                await self.movements_reader.summary(
                    user.user_id, *month_bounds(shift_month(period, -back))
                )
                for back in range(1, PREVIOUS_MONTHS + 1)
            ]
        )
        days = await self.movements_reader.spend_by_day(user.user_id, first, last)
        previous_days: dict[str, tuple[DaySpendView, ...]] = {}
        for back, month in enumerate(previous_months[: LINE_MONTHS - 1], start=1):
            if month.count == 0:
                break  # the line only draws the months right before, while tracked
            earlier = shift_month(period, -back)
            previous_days[earlier] = await self.movements_reader.spend_by_day(
                user.user_id, *month_bounds(earlier)
            )
        window_from = month_bounds(shift_month(period, -(WINDOW_MONTHS - 1)))[0]
        window = await read_expenses(self.movements_reader, user.user_id, window_from, last)

        categories = await self.categories_reader.all(user.user_id)
        # The month under review closed on `last` — snapshot budgets AS OF that
        # day, not the job's date, or we'd read the wrong month's caps.
        budgets = await self.budgets_reader.snapshot(user.user_id, user.currency, last)
        today = self.clock.now().date().isoformat()
        goals = await self.goals_reader.snapshot(user.user_id, user.currency, today)
        accounts = (
            await self.accounts_reader.overview(user.user_id, user.currency)
            if budgets.pockets or budgets.accounts
            else None
        )
        subscriptions = await self.subscriptions_reader.subscriptions(
            user.user_id, user.currency, today
        )
        next_charges = with_amount(
            await self.subscriptions_reader.upcoming_charges(
                user.user_id,
                user.currency,
                *month_bounds(shift_month(period, 1)),
                NEXT_CHARGES_LIMIT,
            )
        )

        facts = CorteFacts(
            period=period,
            summary=summary,
            previous_months=previous_months,
            days=days,
            previous_days=previous_days,
            window=window,
            categories=categories,
            budgets=budgets,
            accounts=accounts,
            goals=goals,
            subscriptions=subscriptions,
            next_charges=next_charges,
            tier=user.tier,
            category_caps_free_limit=self.category_caps_free_limit,
            language=user.language,
            user_key=str(user.user_id),
            currency=user.currency,
        )
        draft = pick_monthly_play(facts)
        composition = compose_corte(facts, (str(uuid4()), draft) if draft else None)
        payload = MONTHLY_PAYLOAD_ADAPTER.validate_python(
            {"version": PAYLOAD_VERSION, "slides": composition.slides}
        )

        output = AgentOutput(
            id=str(uuid4()),
            user_id=user.user_id,
            kind=MONTHLY_SUMMARY,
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
            # Two workers raced the same user — the other one's Corte counts.
            return None
        return output.id
