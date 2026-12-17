"""A loan is stored per person, validated the same way on create and update, and
never reachable from another account."""

from uuid import UUID, uuid4

import pytest
from pydantic import ValidationError

from src.modules.loans.adapters.inbound.http.schemas import LoanRequest
from src.modules.loans.adapters.outbound.persistence.documents.loan_document import (
    LoanDocument,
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
from src.modules.loans.domain.entities.loan import Loan
from src.modules.loans.domain.errors import InvalidLoanError, LoanNotFoundError

USER = uuid4()
OTHER = uuid4()


class FakeLoanRepository:
    def __init__(self) -> None:
        self.loans: list[Loan] = []

    async def list_by_user(self, user_id: UUID) -> list[Loan]:
        return [loan for loan in self.loans if loan.user_id == user_id]

    async def find(self, user_id: UUID, loan_id: str) -> Loan | None:
        for loan in self.loans:
            if loan.id == loan_id and loan.user_id == user_id:
                return loan
        return None

    async def save(self, loan: Loan) -> None:
        for index, existing in enumerate(self.loans):
            if existing.id == loan.id:
                self.loans[index] = loan
                return
        self.loans.append(loan)

    async def delete(self, user_id: UUID, loan_id: str) -> None:
        self.loans = [
            loan for loan in self.loans if not (loan.id == loan_id and loan.user_id == user_id)
        ]


def fields(**over: object) -> dict[str, object]:
    return {
        "name": "Crédito de vivienda",
        "bank": "BBVA",
        "kind": "fixed",
        "rate_ea": 0.112,
        "balance": 142_350_000,
        "as_of": "2026-12-16",
        "payment": 1_634_720.4,
        "insurance": 86_000,
        "pay_day": 5,
        **over,
    }


async def create(repo: FakeLoanRepository, user: UUID = USER, **over: object) -> str:
    loan = await CreateLoanUseCase(repo).execute(CreateLoanInputDTO(user_id=user, **fields(**over)))  # type: ignore[arg-type]
    return loan.id


async def test_a_loan_is_created_and_listed_for_its_owner_only() -> None:
    repo = FakeLoanRepository()
    await create(repo)
    mine = await ListLoansUseCase(repo).execute(ListLoansInputDTO(user_id=USER))
    theirs = await ListLoansUseCase(repo).execute(ListLoansInputDTO(user_id=OTHER))
    assert [loan.bank for loan in mine.loans] == ["BBVA"]
    assert mine.loans[0].payment == 1_634_720.4
    assert theirs.loans == []


async def test_a_fixed_loan_drops_any_inflation_it_was_sent() -> None:
    repo = FakeLoanRepository()
    await create(repo, inflation_ea=0.05)
    assert repo.loans[0].inflation_ea == 0
    await create(repo, kind="uvr", rate_ea=0.075, inflation_ea=0.05)
    assert repo.loans[1].inflation_ea == 0.05


@pytest.mark.parametrize(
    "bad",
    [
        {"rate_ea": 11.2},
        {"rate_ea": 0},
        {"payment": 0},
        {"balance": -1},
        {"pay_day": 32},
        {"as_of": "16/12/2026"},
        {"name": "   "},
        {"bank": "x" * 41},
    ],
)
async def test_a_loan_that_makes_no_sense_is_refused(bad: dict[str, object]) -> None:
    repo = FakeLoanRepository()
    with pytest.raises(InvalidLoanError):
        await create(repo, **bad)
    assert repo.loans == []


async def test_an_update_stores_the_prepayment_and_the_adjustment() -> None:
    repo = FakeLoanRepository()
    loan_id = await create(repo)
    updated = await UpdateLoanUseCase(repo).execute(
        UpdateLoanInputDTO(
            user_id=USER,
            loan_id=loan_id,
            **fields(  # type: ignore[arg-type]
                balance=137_350_000,
                adjusted_on="2026-12-20",
                extra_monthly=200_000,
                prepayments=[
                    PrepaymentDTO(id="p1", on="2026-12-16", amount=5_000_000, mode="term")
                ],
            ),
        )
    )
    assert updated.id == loan_id
    assert updated.balance == 137_350_000
    assert updated.adjusted_on == "2026-12-20"
    assert updated.extra_monthly == 200_000
    assert [p.amount for p in updated.prepayments] == [5_000_000]
    assert len(repo.loans) == 1


async def test_nobody_updates_or_deletes_a_loan_that_is_not_theirs() -> None:
    repo = FakeLoanRepository()
    loan_id = await create(repo)
    with pytest.raises(LoanNotFoundError):
        await UpdateLoanUseCase(repo).execute(
            UpdateLoanInputDTO(user_id=OTHER, loan_id=loan_id, **fields(balance=1))  # type: ignore[arg-type]
        )
    with pytest.raises(LoanNotFoundError):
        await DeleteLoanUseCase(repo).execute(DeleteLoanInputDTO(user_id=OTHER, loan_id=loan_id))
    assert repo.loans[0].balance == 142_350_000


async def test_the_owner_deletes_it() -> None:
    repo = FakeLoanRepository()
    loan_id = await create(repo)
    await DeleteLoanUseCase(repo).execute(DeleteLoanInputDTO(user_id=USER, loan_id=loan_id))
    assert repo.loans == []


async def test_a_loan_needs_no_bank() -> None:
    repo = FakeLoanRepository()
    await create(repo, bank="  ")
    assert repo.loans[0].bank == ""


async def test_a_new_loan_is_announced_the_day_before_unless_it_says_otherwise() -> None:
    repo = FakeLoanRepository()
    await create(repo)
    await create(repo, remind="week_before")
    assert [loan.remind for loan in repo.loans] == ["day_before", "week_before"]
    listed = await ListLoansUseCase(repo).execute(ListLoansInputDTO(user_id=USER))
    assert [loan.remind for loan in listed.loans] == ["day_before", "week_before"]


async def test_an_update_changes_the_notice_only_when_it_carries_one() -> None:
    repo = FakeLoanRepository()
    loan_id = await create(repo, remind="three_days")

    async def update(**over: object) -> str:
        output = await UpdateLoanUseCase(repo).execute(
            UpdateLoanInputDTO(user_id=USER, loan_id=loan_id, **fields(**over))  # type: ignore[arg-type]
        )
        return output.remind

    # A client that predates the field sends the loan without it: nothing is lost.
    assert await update(balance=140_000_000) == "three_days"
    assert await update(remind="none") == "none"


async def test_an_unknown_notice_is_refused_by_the_use_case_and_by_the_body() -> None:
    repo = FakeLoanRepository()
    with pytest.raises(InvalidLoanError):
        await create(repo, remind="two_days")
    assert repo.loans == []
    with pytest.raises(ValidationError):
        LoanRequest(**fields(remind="two_days"))  # type: ignore[arg-type]
    assert LoanRequest(**fields()).remind is None  # type: ignore[arg-type]


def test_a_loan_stored_before_reminders_existed_reads_as_the_day_before() -> None:
    assert LoanDocument.model_fields["remind"].default == "day_before"
