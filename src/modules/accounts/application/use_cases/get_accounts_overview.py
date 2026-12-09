from dataclasses import dataclass

from src.modules.accounts.application.dto.account import AccountDTO, AccountOverviewDTO
from src.modules.accounts.application.dto.accounts_overview import (
    AccountsOverviewInputDTO,
    AccountsOverviewOutputDTO,
)
from src.modules.accounts.application.dto.credit_card import CreditCardDTO
from src.modules.accounts.application.dto.pocket import PocketDTO
from src.modules.accounts.application.ports.account_repository import AccountRepository
from src.modules.accounts.application.ports.credit_card_repository import (
    CreditCardRepository,
)
from src.modules.accounts.application.ports.pocket_repository import PocketRepository
from src.modules.accounts.application.ports.pocket_spend_reader import PocketSpendReader
from src.modules.accounts.domain.pocket_balance import free_money, pocket_balance


@dataclass
class GetAccountsOverviewUseCase:
    """Single read behind the Accounts screen: three indexed queries, totals here.

    The aggregates are derived, never persisted — a stored total is one more
    thing that can drift out of sync with its parts. That goes for each account's
    pockets too: what they spent and what is left comes from the expenses that name
    them, and `free` from the account's balance minus what they hold.

    Someone without pockets pays one more indexed read and no aggregation at all — this
    is also what Home reads for the balances, on every load.
    """

    account_repository: AccountRepository
    credit_card_repository: CreditCardRepository
    pocket_repository: PocketRepository
    pocket_spend_reader: PocketSpendReader

    async def execute(self, input_dto: AccountsOverviewInputDTO) -> AccountsOverviewOutputDTO:
        accounts = await self.account_repository.list_by_user(input_dto.user_id)
        cards = await self.credit_card_repository.list_by_user(input_dto.user_id)
        pockets = await self.pocket_repository.list_by_user(input_dto.user_id)
        spent = await self.pocket_spend_reader.spent_by_pocket(
            input_dto.user_id, [pocket.id for pocket in pockets]
        )

        debit_total = sum(a.balance for a in accounts if a.kind == "debit")
        cash_total = sum(a.balance for a in accounts if a.kind == "cash")
        tc_debt = sum(c.debt for c in cards)

        overview: list[AccountOverviewDTO] = []
        for account in accounts:
            held = [p for p in pockets if p.account_id == account.id]
            balances = [
                pocket_balance(allocated=p.allocated, spent=spent.get(p.id, 0)) for p in held
            ]
            overview.append(
                AccountOverviewDTO(
                    **AccountDTO.from_domain(account).model_dump(),
                    pockets=[PocketDTO.build(p, spent=spent.get(p.id, 0)) for p in held],
                    free=free_money(account_balance=account.balance, balances=balances),
                )
            )

        return AccountsOverviewOutputDTO(
            currency=input_dto.currency,
            accounts=overview,
            credit_cards=[CreditCardDTO.from_domain(c) for c in cards],
            debit_total=debit_total,
            cash_total=cash_total,
            tc_debt=tc_debt,
            net_balance=debit_total + cash_total - tc_debt,
            accounts_count=len(accounts),
            credit_cards_count=len(cards),
        )
