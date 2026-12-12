from dataclasses import dataclass
from uuid import UUID

from src.modules.assistant.application.ports.budgets_reader import (
    AccountCapView,
    BudgetsView,
    CapView,
    CategoryCapView,
    PocketCapView,
)
from src.modules.budgets.application.dto.budget_commands import BudgetsSnapshotInputDTO
from src.modules.budgets.application.use_cases.get_budgets_snapshot import (
    GetBudgetsSnapshotUseCase,
)


@dataclass
class BudgetsBudgetsReader:
    """`BudgetsReader` backed by budgets — the same snapshot the screen reads,
    so the agent can never quote a different ceiling than Presupuestos shows."""

    get_budgets_snapshot: GetBudgetsSnapshotUseCase

    async def snapshot(self, user_id: UUID, currency: str, today: str) -> BudgetsView:
        output = await self.get_budgets_snapshot.execute(
            BudgetsSnapshotInputDTO(user_id=user_id, currency=currency, today=today)
        )
        month = output.month
        return BudgetsView(
            period=output.period,
            days_left=output.days_left,
            days_elapsed=output.days_elapsed,
            total_days=output.total_days,
            month=None
            if month is None
            else CapView(
                id=month.id,
                target=month.target,
                spent=month.spent,
                remaining=month.remaining,
                per_day=month.per_day,
                projected=month.projected,
                over=month.over,
                used=month.used,
                runs_out_on=month.runs_out_on,
            ),
            categories=tuple(
                CategoryCapView(
                    id=c.id,
                    category_id=c.category_id,
                    target=c.target,
                    spent=c.spent,
                    remaining=c.remaining,
                    over=c.over,
                    used=c.used,
                    per_day=c.per_day,
                    runs_out_on=c.runs_out_on,
                )
                for c in output.categories
            ),
            pockets=tuple(
                PocketCapView(
                    id=p.id,
                    pocket_id=p.pocket_id,
                    account_id=p.account_id,
                    target=p.target,
                    spent=p.spent,
                    remaining=p.remaining,
                    over=p.over,
                    used=p.used,
                    per_day=p.per_day,
                    runs_out_on=p.runs_out_on,
                )
                for p in output.pockets
            ),
            accounts=tuple(
                AccountCapView(
                    id=a.id,
                    account_id=a.account_id,
                    target=a.target,
                    spent=a.spent,
                    remaining=a.remaining,
                    over=a.over,
                    used=a.used,
                    per_day=a.per_day,
                    runs_out_on=a.runs_out_on,
                )
                for a in output.accounts
            ),
        )
