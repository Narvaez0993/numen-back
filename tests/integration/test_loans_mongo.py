"""Loans against a real MongoDB: what only the store can answer — that a loan comes
back as it was saved (floats, prepayments and all), that an update replaces it in
place, and that one person never reads or touches another's."""

from typing import Any
from uuid import uuid4

from pymongo import AsyncMongoClient

from src.modules.loans.adapters.outbound.persistence.repositories.mongo_loan_repository import (
    MongoLoanRepository,
)
from src.modules.loans.application.dto.loan import PrepaymentDTO
from src.modules.loans.application.dto.loan_commands import (
    CreateLoanInputDTO,
    DeleteLoanInputDTO,
    ListLoansInputDTO,
    UpdateLoanInputDTO,
)
from src.modules.loans.application.use_cases.create_loan import CreateLoanUseCase
from src.modules.loans.application.use_cases.delete_loan import DeleteLoanUseCase
from src.modules.loans.application.use_cases.list_loans import ListLoansUseCase
from src.modules.loans.application.use_cases.update_loan import UpdateLoanUseCase

FIELDS: dict[str, Any] = {
    "name": "Crédito de vivienda",
    "bank": "BBVA",
    "kind": "fixed",
    "rate_ea": 0.112,
    "balance": 142_350_000,
    "as_of": "2026-12-16",
    "payment": 1_634_720.4137,
    "insurance": 86_000,
    "pay_day": 5,
}


async def test_a_loan_survives_the_round_trip_and_stays_with_its_owner(
    mongo_client: AsyncMongoClient[Any],
) -> None:
    repo = MongoLoanRepository()
    owner, other = uuid4(), uuid4()

    created = await CreateLoanUseCase(repo).execute(CreateLoanInputDTO(user_id=owner, **FIELDS))
    await CreateLoanUseCase(repo).execute(
        CreateLoanInputDTO(user_id=other, **{**FIELDS, "bank": "Otro banco"})
    )

    mine = (await ListLoansUseCase(repo).execute(ListLoansInputDTO(user_id=owner))).loans
    assert [loan.bank for loan in mine] == ["BBVA"]
    assert mine[0].payment == 1_634_720.4137
    assert mine[0].prepayments == []

    updated = await UpdateLoanUseCase(repo).execute(
        UpdateLoanInputDTO(
            user_id=owner,
            loan_id=created.id,
            **{
                **FIELDS,
                "balance": 137_350_000,
                "adjusted_on": "2026-12-20",
                "extra_monthly": 200_000,
                "prepayments": [
                    PrepaymentDTO(id="p1", on="2026-12-16", amount=5_000_000, mode="term")
                ],
            },
        )
    )
    assert updated.id == created.id

    again = (await ListLoansUseCase(repo).execute(ListLoansInputDTO(user_id=owner))).loans
    assert len(again) == 1
    assert again[0].balance == 137_350_000
    assert again[0].adjusted_on == "2026-12-20"
    assert again[0].extra_monthly == 200_000
    assert [(p.amount, p.mode) for p in again[0].prepayments] == [(5_000_000, "term")]

    theirs = (await ListLoansUseCase(repo).execute(ListLoansInputDTO(user_id=other))).loans
    assert [loan.balance for loan in theirs] == [142_350_000]

    await DeleteLoanUseCase(repo).execute(DeleteLoanInputDTO(user_id=owner, loan_id=created.id))
    assert (await ListLoansUseCase(repo).execute(ListLoansInputDTO(user_id=owner))).loans == []
    assert len((await ListLoansUseCase(repo).execute(ListLoansInputDTO(user_id=other))).loans) == 1
