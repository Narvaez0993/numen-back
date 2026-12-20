"""The currency change against a real MongoDB: what only the store can answer — that
every collection denominated in the home currency is rewritten in place, that the
documents still load through Beanie afterwards, and that another person's are not
touched."""

from typing import Any
from uuid import UUID, uuid4

from pymongo import AsyncMongoClient

from src.modules.accounts.adapters.outbound.persistence.documents.account_document import (
    AccountDocument,
)
from src.modules.accounts.adapters.outbound.persistence.documents.pocket_document import (
    PocketDocument,
)
from src.modules.auth.adapters.outbound.currency.sources_currency_scope import (
    SourcesCurrencyScope,
)
from src.modules.budgets.adapters.outbound.persistence.documents.budget_document import (
    BudgetDocument,
)
from src.modules.debts.adapters.outbound.persistence.documents.shared_event_document import (
    SharedEventDocument,
)
from src.modules.loans.adapters.outbound.persistence.documents.loan_document import (
    LoanDocument,
    PrepaymentEmbedded,
)


async def seed(user_id: str) -> None:
    await AccountDocument(
        user_id=user_id,
        kind="bank",
        name="Ahorros",
        icon="bank",
        color="#000000",
        currency="USD",
        balance=100_000_000,
        initial_balance=100_000_000,
    ).insert()
    await PocketDocument(
        user_id=user_id, account_id="acc", name="Viaje", allocated=20_000_000
    ).insert()
    await BudgetDocument(
        user_id=user_id, scope="global", target=300_000_000, since="2026-12"
    ).insert()
    await SharedEventDocument(
        user_id=user_id, name="Asado", total=12_345, occurred_on="2026-12-01"
    ).insert()
    await LoanDocument(
        user_id=user_id,
        name="Carro",
        bank="BBVA",
        kind="fixed",
        rate_ea=0.112,
        balance=4_000_000_000.0,
        as_of="2026-12-16",
        payment=163_472_041.37,
        pay_day=5,
        prepayments=[
            PrepaymentEmbedded(id="p1", on="2026-12-10", amount=50_000_000.0, mode="term")
        ],
    ).insert()


async def test_changing_the_currency_keeps_every_typed_number(
    mongo_client: AsyncMongoClient[Any],
) -> None:
    owner, other = str(uuid4()), str(uuid4())
    await seed(owner)
    await seed(other)

    await SourcesCurrencyScope().restamp(UUID(owner), "USD", "COP")

    account = await AccountDocument.find_one({"user_id": owner})
    assert account is not None
    assert (account.currency, account.balance, account.initial_balance) == (
        "COP",
        1_000_000,
        1_000_000,
    )
    pocket = await PocketDocument.find_one({"user_id": owner})
    assert pocket is not None
    assert pocket.allocated == 200_000
    budget = await BudgetDocument.find_one({"user_id": owner})
    assert budget is not None
    assert budget.target == 3_000_000
    event = await SharedEventDocument.find_one({"user_id": owner})
    assert event is not None
    assert event.total == 123  # 123.45 rounds half up
    loan = await LoanDocument.find_one({"user_id": owner})
    assert loan is not None
    assert (loan.balance, loan.payment) == (40_000_000.0, 1_634_720.4137)
    assert [p.amount for p in loan.prepayments] == [500_000.0]
    assert loan.rate_ea == 0.112

    untouched = await AccountDocument.find_one({"user_id": other})
    assert untouched is not None
    assert (untouched.currency, untouched.balance) == ("USD", 100_000_000)
    other_pocket = await PocketDocument.find_one({"user_id": other})
    assert other_pocket is not None
    assert other_pocket.allocated == 20_000_000
