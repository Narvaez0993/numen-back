from typing import Protocol
from uuid import UUID

from src.modules.loans.domain.entities.loan import Loan


class LoanRepository(Protocol):
    """Outbound port: persistence of `Loan` (per user)."""

    async def list_by_user(self, user_id: UUID) -> list[Loan]: ...

    async def find(self, user_id: UUID, loan_id: str) -> Loan | None: ...

    async def save(self, loan: Loan) -> None: ...

    async def delete(self, user_id: UUID, loan_id: str) -> None: ...
