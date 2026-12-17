from typing import cast
from uuid import UUID

from src.modules.loans.adapters.outbound.persistence.documents.loan_document import (
    LoanDocument,
    PrepaymentEmbedded,
)
from src.modules.loans.domain.entities.loan import Loan, LoanKind, Prepayment, PrepaymentMode
from src.shared.domain.remind import as_remind


class LoanMapper:
    @staticmethod
    def to_domain(doc: LoanDocument) -> Loan:
        return Loan(
            id=doc.id,
            user_id=UUID(doc.user_id),
            name=doc.name,
            bank=doc.bank,
            kind=cast(LoanKind, doc.kind),
            rate_ea=doc.rate_ea,
            inflation_ea=doc.inflation_ea,
            balance=doc.balance,
            as_of=doc.as_of,
            payment=doc.payment,
            insurance=doc.insurance,
            pay_day=doc.pay_day,
            extra_monthly=doc.extra_monthly,
            adjusted_on=doc.adjusted_on,
            prepayments=tuple(
                Prepayment(id=p.id, on=p.on, amount=p.amount, mode=cast(PrepaymentMode, p.mode))
                for p in doc.prepayments
            ),
            created_at=doc.created_at,
            remind=as_remind(doc.remind),
        )

    @staticmethod
    def to_document(loan: Loan) -> LoanDocument:
        return LoanDocument(
            id=loan.id,
            user_id=str(loan.user_id),
            name=loan.name,
            bank=loan.bank,
            kind=loan.kind,
            rate_ea=loan.rate_ea,
            inflation_ea=loan.inflation_ea,
            balance=loan.balance,
            as_of=loan.as_of,
            payment=loan.payment,
            insurance=loan.insurance,
            pay_day=loan.pay_day,
            extra_monthly=loan.extra_monthly,
            adjusted_on=loan.adjusted_on,
            prepayments=[
                PrepaymentEmbedded(id=p.id, on=p.on, amount=p.amount, mode=p.mode)
                for p in loan.prepayments
            ],
            created_at=loan.created_at,
            remind=loan.remind,
        )
