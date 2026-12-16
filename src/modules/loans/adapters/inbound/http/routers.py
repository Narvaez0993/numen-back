from fastapi import APIRouter, Depends, status

from src.modules.loans.adapters.inbound.http.schemas import (
    LoanRequest,
    LoanResponse,
    LoansResponse,
)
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
from src.shared.adapters.inbound.http.dependencies import CallerContext, get_caller

router = APIRouter(prefix="/loans", tags=["loans"])


def _depends_list() -> ListLoansUseCase:
    from src.core.di.container import get_container

    return get_container().list_loans_use_case


def _depends_create() -> CreateLoanUseCase:
    from src.core.di.container import get_container

    return get_container().create_loan_use_case


def _depends_update() -> UpdateLoanUseCase:
    from src.core.di.container import get_container

    return get_container().update_loan_use_case


def _depends_delete() -> DeleteLoanUseCase:
    from src.core.di.container import get_container

    return get_container().delete_loan_use_case


@router.get("", response_model=LoansResponse)
async def list_loans(
    caller: CallerContext = Depends(get_caller),
    use_case: ListLoansUseCase = Depends(_depends_list),
) -> LoansResponse:
    """Every loan the caller keeps. What is owed today and the schedule are derived
    from these terms; nothing here is a figure that could go stale."""
    output = await use_case.execute(ListLoansInputDTO(user_id=caller.user_id))
    return LoansResponse(**output.model_dump())


@router.post("", status_code=status.HTTP_201_CREATED, response_model=LoanResponse)
async def create_loan(
    body: LoanRequest,
    caller: CallerContext = Depends(get_caller),
    use_case: CreateLoanUseCase = Depends(_depends_create),
) -> LoanResponse:
    output = await use_case.execute(CreateLoanInputDTO(user_id=caller.user_id, **body.model_dump()))
    return LoanResponse(**output.model_dump())


@router.put("/{loan_id}", response_model=LoanResponse)
async def update_loan(
    loan_id: str,
    body: LoanRequest,
    caller: CallerContext = Depends(get_caller),
    use_case: UpdateLoanUseCase = Depends(_depends_update),
) -> LoanResponse:
    """Replaces the loan with how it stands now: after a prepayment, after matching
    the bank's balance, or after an edit."""
    output = await use_case.execute(
        UpdateLoanInputDTO(user_id=caller.user_id, loan_id=loan_id, **body.model_dump())
    )
    return LoanResponse(**output.model_dump())


@router.delete("/{loan_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_loan(
    loan_id: str,
    caller: CallerContext = Depends(get_caller),
    use_case: DeleteLoanUseCase = Depends(_depends_delete),
) -> None:
    await use_case.execute(DeleteLoanInputDTO(user_id=caller.user_id, loan_id=loan_id))
