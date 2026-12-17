from uuid import UUID

from src.modules.loans.adapters.outbound.persistence.documents.loan_document import (
    LoanDocument,
)
from src.modules.loans.adapters.outbound.persistence.mappers.loan_mapper import LoanMapper
from src.modules.loans.domain.entities.loan import Loan
from src.shared.adapters.outbound.persistence.mongo import current_session


class MongoLoanRepository:
    """Beanie/Mongo implementation of `LoanRepository`. Every read is tenant-scoped."""

    async def list_by_user(self, user_id: UUID) -> list[Loan]:
        docs = await LoanDocument.find({"user_id": str(user_id)}).to_list()
        return [LoanMapper.to_domain(doc) for doc in docs]

    async def find(self, user_id: UUID, loan_id: str) -> Loan | None:
        doc = await LoanDocument.find_one(
            LoanDocument.id == loan_id,
            LoanDocument.user_id == str(user_id),
        )
        return LoanMapper.to_domain(doc) if doc else None

    async def save(self, loan: Loan) -> None:
        session = current_session()
        fresh = LoanMapper.to_document(loan)
        existing = await LoanDocument.find_one(
            LoanDocument.id == loan.id,
            LoanDocument.user_id == str(loan.user_id),
            session=session,
        )
        if existing is None:
            await fresh.insert(session=session)
            return
        for field in (
            "name",
            "bank",
            "kind",
            "rate_ea",
            "inflation_ea",
            "balance",
            "as_of",
            "payment",
            "insurance",
            "pay_day",
            "extra_monthly",
            "adjusted_on",
            "prepayments",
            "remind",
        ):
            setattr(existing, field, getattr(fresh, field))
        await existing.save(session=session)

    async def delete(self, user_id: UUID, loan_id: str) -> None:
        doc = await LoanDocument.find_one(
            LoanDocument.id == loan_id,
            LoanDocument.user_id == str(user_id),
        )
        if doc is not None:
            await doc.delete(session=current_session())
