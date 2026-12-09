from datetime import UTC, datetime
from uuid import UUID, uuid4

from src.modules.accounts.domain.entities.account import Account, AccountKind
from src.modules.accounts.domain.entities.credit_card import CreditCard
from src.modules.accounts.domain.entities.pocket import Pocket

FIXED_NOW = datetime(2026, 7, 1, 12, 0, 0, tzinfo=UTC)


class FixedClock:
    def now(self) -> datetime:
        return FIXED_NOW


class InMemoryAccountRepository:
    """In-memory `AccountRepository` for use-case unit tests (no Mongo)."""

    def __init__(self, *accounts: Account) -> None:
        self.accounts: list[Account] = list(accounts)

    async def list_by_user(self, user_id: UUID) -> list[Account]:
        return [a for a in self.accounts if a.user_id == user_id]

    async def find(self, user_id: UUID, account_id: str) -> Account | None:
        return next(
            (a for a in self.accounts if a.id == account_id and a.user_id == user_id),
            None,
        )

    async def save(self, account: Account) -> None:
        self.accounts = [a for a in self.accounts if a.id != account.id]
        self.accounts.append(account)

    async def delete(self, user_id: UUID, account_id: str) -> None:
        self.accounts = [
            a for a in self.accounts if not (a.id == account_id and a.user_id == user_id)
        ]


class InMemoryCreditCardRepository:
    def __init__(self, *cards: CreditCard) -> None:
        self.cards: list[CreditCard] = list(cards)

    async def list_by_user(self, user_id: UUID) -> list[CreditCard]:
        return [c for c in self.cards if c.user_id == user_id]

    async def find(self, user_id: UUID, card_id: str) -> CreditCard | None:
        return next((c for c in self.cards if c.id == card_id and c.user_id == user_id), None)

    async def save(self, card: CreditCard) -> None:
        self.cards = [c for c in self.cards if c.id != card.id]
        self.cards.append(card)

    async def delete(self, user_id: UUID, card_id: str) -> None:
        self.cards = [c for c in self.cards if not (c.id == card_id and c.user_id == user_id)]


class InMemoryPocketRepository:
    def __init__(self, *pockets: Pocket) -> None:
        self.pockets: list[Pocket] = list(pockets)

    async def list_by_user(self, user_id: UUID) -> list[Pocket]:
        return [p for p in self.pockets if p.user_id == user_id]

    async def list_by_account(self, user_id: UUID, account_id: str) -> list[Pocket]:
        return [p for p in self.pockets if p.user_id == user_id and p.account_id == account_id]

    async def find(self, user_id: UUID, pocket_id: str) -> Pocket | None:
        return next((p for p in self.pockets if p.id == pocket_id and p.user_id == user_id), None)

    async def save(self, pocket: Pocket) -> None:
        self.pockets = [p for p in self.pockets if p.id != pocket.id]
        self.pockets.append(pocket)

    async def delete(self, user_id: UUID, pocket_id: str) -> None:
        self.pockets = [p for p in self.pockets if not (p.id == pocket_id and p.user_id == user_id)]

    async def delete_by_account(self, user_id: UUID, account_id: str) -> None:
        self.pockets = [
            p for p in self.pockets if not (p.user_id == user_id and p.account_id == account_id)
        ]


class FakePocketSpendReader:
    """All-time spending per pocket id, fixed per test."""

    def __init__(self, spent: dict[str, int] | None = None) -> None:
        self.spent = dict(spent or {})
        self.reads = 0

    async def spent_by_pocket(self, user_id: UUID, pocket_ids: list[str]) -> dict[str, int]:
        if not pocket_ids:
            return {}
        self.reads += 1
        return {pid: amount for pid, amount in self.spent.items() if pid in pocket_ids}


def make_pocket(
    user_id: UUID, account_id: str, *, name: str = "Gastos del mes", allocated: int = 0
) -> Pocket:
    return Pocket.create(
        user_id=user_id,
        account_id=account_id,
        name=name,
        allocated=allocated,
        created_at=FIXED_NOW,
    )


def make_account(
    user_id: UUID,
    *,
    kind: AccountKind = "debit",
    name: str = "Nequi",
    balance: int = 450_000,
    currency: str = "COP",
) -> Account:
    return Account.create(
        user_id=user_id,
        kind=kind,
        name=name,
        sub="",
        icon="building-bank",
        color="mint",
        currency=currency,
        balance=balance,
        created_at=FIXED_NOW,
    )


def make_card(
    user_id: UUID,
    *,
    name: str = "Visa",
    debt: int = 850_000,
    limit: int = 5_000_000,
    currency: str = "COP",
) -> CreditCard:
    return CreditCard.create(
        user_id=user_id,
        name=name,
        icon="credit-card",
        color="coral",
        currency=currency,
        debt=debt,
        limit=limit,
        cutoff_day=25,
        due_day=5,
        created_at=FIXED_NOW,
    )


def new_user_id() -> UUID:
    return uuid4()
