import asyncio
from dataclasses import dataclass
from datetime import date

from src.modules.budgets.application.dto.budget import CapDTO
from src.modules.budgets.application.dto.budget_commands import BudgetsSnapshotInputDTO
from src.modules.budgets.application.dto.snapshot import (
    AccountCapDTO,
    BudgetsSnapshotDTO,
    CategoryCapDTO,
    PocketCapDTO,
)
from src.modules.budgets.application.ports.account_reader import AccountReader
from src.modules.budgets.application.ports.budget_repository import BudgetRepository
from src.modules.budgets.application.ports.pocket_reader import PocketReader
from src.modules.budgets.application.ports.spend_reader import SpendReader
from src.modules.budgets.domain import spending_cap
from src.modules.budgets.domain.entities.budget import Budget
from src.shared.domain.period import MonthPeriod

# Enough to answer "where did it go" without turning the row into a second movements
# list — the row links to the filtered list for the rest.
TOP_MERCHANTS = 3


@dataclass
class GetBudgetsSnapshotUseCase:
    """The Topes screen: every cap the user set — categories, pockets and accounts — and
    where the categories' money went.

    Only what the user put a cap on is computed. Everything else is spending they chose
    not to watch, and a cap the app invents is not a cap. That goes for the aggregations
    too: the pocket and account groupings only run for someone who has such a cap.
    """

    budget_repository: BudgetRepository
    spend_reader: SpendReader
    pocket_reader: PocketReader
    account_reader: AccountReader

    async def execute(self, input_dto: BudgetsSnapshotInputDTO) -> BudgetsSnapshotDTO:
        today = date.fromisoformat(input_dto.today)
        period = MonthPeriod.containing(today)
        budgets = await self.budget_repository.list_by_user(input_dto.user_id)

        by_category = await self.spend_reader.by_category(
            input_dto.user_id, period.first_day, period.last_day
        )
        spend = {row.category_id: row for row in by_category}
        # The month's expenses, without a second aggregation: the grouping already
        # covers every expense in the range, unclassified included.
        month_spent = sum(row.spent for row in by_category)

        watched = [b for b in budgets if b.scope == "category" and b.category_id is not None]
        # One round trip per watched category, in parallel: Free allows two of them and
        # Plus a handful, so the fan-out is bounded by the plan, not by the history.
        merchants = await asyncio.gather(
            *(
                self.spend_reader.top_merchants(
                    input_dto.user_id,
                    period.first_day,
                    period.last_day,
                    cap.category_id,
                    TOP_MERCHANTS,
                )
                for cap in watched
            )
        )

        categories: list[CategoryCapDTO] = []
        for cap, rows in zip(watched, merchants, strict=True):
            # A watched category with no expenses yet is 0 spent, not a missing row.
            row = spend.get(cap.category_id)
            categories.append(
                CategoryCapDTO.for_category(
                    cap,
                    self._progress(cap, spent=row.spent if row else 0, period=period, today=today),
                    count=row.count if row else 0,
                    merchants=list(rows),
                )
            )
        # Most urgent first: the closest to its cap, not the biggest number.
        categories.sort(key=lambda category: category.used, reverse=True)

        pockets = await self._pocket_caps(input_dto, budgets, period, today)
        accounts = await self._account_caps(input_dto, budgets, period, today)

        month = next((b for b in budgets if b.scope == "global"), None)
        return BudgetsSnapshotDTO(
            currency=input_dto.currency,
            period=period.key,
            days_left=period.days_left,
            days_elapsed=period.days_elapsed,
            total_days=period.total_days,
            month=(
                None
                if month is None
                else CapDTO.build(
                    month, self._progress(month, spent=month_spent, period=period, today=today)
                )
            ),
            categories=categories,
            pockets=pockets,
            accounts=accounts,
        )

    async def _pocket_caps(
        self,
        input_dto: BudgetsSnapshotInputDTO,
        budgets: list[Budget],
        period: MonthPeriod,
        today: date,
    ) -> list[PocketCapDTO]:
        watched = [b for b in budgets if b.scope == "pocket" and b.pocket_id is not None]
        if not watched:
            return []
        # A cap on a pocket the user has since deleted is left out, not shown as $0.
        accounts_of = await self.pocket_reader.accounts_of(
            input_dto.user_id, [str(b.pocket_id) for b in watched]
        )
        rows = {
            row.pocket_id: row
            for row in await self.spend_reader.by_pocket(
                input_dto.user_id, period.first_day, period.last_day
            )
        }
        caps = [
            PocketCapDTO.for_pocket(
                cap,
                self._progress(
                    cap,
                    spent=rows[str(cap.pocket_id)].spent if str(cap.pocket_id) in rows else 0,
                    period=period,
                    today=today,
                ),
                account_id=accounts_of[str(cap.pocket_id)],
                count=rows[str(cap.pocket_id)].count if str(cap.pocket_id) in rows else 0,
            )
            for cap in watched
            if str(cap.pocket_id) in accounts_of
        ]
        caps.sort(key=lambda cap: cap.used, reverse=True)
        return caps

    async def _account_caps(
        self,
        input_dto: BudgetsSnapshotInputDTO,
        budgets: list[Budget],
        period: MonthPeriod,
        today: date,
    ) -> list[AccountCapDTO]:
        watched = [b for b in budgets if b.scope == "account" and b.account_id is not None]
        if not watched:
            return []
        existing = await self.account_reader.existing(
            input_dto.user_id, [str(b.account_id) for b in watched]
        )
        rows = {
            row.account_id: row
            for row in await self.spend_reader.by_account(
                input_dto.user_id, period.first_day, period.last_day
            )
        }
        caps = [
            AccountCapDTO.for_account(
                cap,
                self._progress(
                    cap,
                    spent=rows[str(cap.account_id)].spent if str(cap.account_id) in rows else 0,
                    period=period,
                    today=today,
                ),
                count=rows[str(cap.account_id)].count if str(cap.account_id) in rows else 0,
            )
            for cap in watched
            if str(cap.account_id) in existing
        ]
        caps.sort(key=lambda cap: cap.used, reverse=True)
        return caps

    @staticmethod
    def _progress(
        budget: Budget, *, spent: int, period: MonthPeriod, today: date
    ) -> spending_cap.CapProgress:
        return spending_cap.progress(
            target=budget.target,
            spent=spent,
            days_left=period.days_left,
            days_elapsed=period.days_elapsed,
            total_days=period.total_days,
            today=today,
        )
