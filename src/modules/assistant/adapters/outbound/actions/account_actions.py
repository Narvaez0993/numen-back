from dataclasses import dataclass

from src.modules.accounts.application.dto.account_commands import (
    CreateAccountInputDTO,
    DeleteAccountInputDTO,
    UpdateAccountInputDTO,
)
from src.modules.accounts.application.dto.credit_card_commands import (
    CreateCreditCardInputDTO,
    DeleteCreditCardInputDTO,
    UpdateCreditCardInputDTO,
)
from src.modules.accounts.application.dto.pocket_commands import (
    CreatePocketInputDTO,
    DeletePocketInputDTO,
    UpdatePocketInputDTO,
)
from src.modules.accounts.application.use_cases.create_account import CreateAccountUseCase
from src.modules.accounts.application.use_cases.create_credit_card import (
    CreateCreditCardUseCase,
)
from src.modules.accounts.application.use_cases.create_pocket import CreatePocketUseCase
from src.modules.accounts.application.use_cases.delete_account import DeleteAccountUseCase
from src.modules.accounts.application.use_cases.delete_credit_card import (
    DeleteCreditCardUseCase,
)
from src.modules.accounts.application.use_cases.delete_pocket import DeletePocketUseCase
from src.modules.accounts.application.use_cases.update_account import UpdateAccountUseCase
from src.modules.accounts.application.use_cases.update_credit_card import (
    UpdateCreditCardUseCase,
)
from src.modules.accounts.application.use_cases.update_pocket import UpdatePocketUseCase
from src.modules.assistant.adapters.outbound.actions.routing_action_executor import unsupported
from src.modules.assistant.application.ports.action_executor import ActionCommand


@dataclass
class AccountActions:
    create_account: CreateAccountUseCase
    update_account: UpdateAccountUseCase
    delete_account: DeleteAccountUseCase

    async def run(self, command: ActionCommand) -> str | None:
        p = command.payload
        target = command.target_id or ""
        if command.action == "create":
            created = await self.create_account.execute(
                CreateAccountInputDTO(
                    user_id=command.user_id,
                    tier=command.tier,
                    currency=command.currency,
                    kind=p["kind"],
                    name=p["name"],
                    balance=p.get("balance") or 0,
                )
            )
            return created.id
        if command.action == "update":
            updated = await self.update_account.execute(
                UpdateAccountInputDTO(
                    user_id=command.user_id,
                    account_id=target,
                    name=p.get("name"),
                    balance=p.get("balance"),
                )
            )
            return updated.id
        if command.action == "delete":
            await self.delete_account.execute(
                DeleteAccountInputDTO(user_id=command.user_id, account_id=target)
            )
            return None
        raise unsupported(command)


@dataclass
class CreditCardActions:
    create_credit_card: CreateCreditCardUseCase
    update_credit_card: UpdateCreditCardUseCase
    delete_credit_card: DeleteCreditCardUseCase

    async def run(self, command: ActionCommand) -> str | None:
        p = command.payload
        target = command.target_id or ""
        if command.action == "create":
            created = await self.create_credit_card.execute(
                CreateCreditCardInputDTO(
                    user_id=command.user_id,
                    tier=command.tier,
                    currency=command.currency,
                    name=p["name"],
                    debt=p.get("debt") or 0,
                    limit=p["limit"],
                    cutoff_day=p["cutoff_day"],
                    due_day=p.get("due_day"),
                )
            )
            return created.id
        if command.action == "update":
            updated = await self.update_credit_card.execute(
                UpdateCreditCardInputDTO(
                    user_id=command.user_id,
                    card_id=target,
                    name=p.get("name"),
                    debt=p.get("debt"),
                    limit=p.get("limit"),
                    cutoff_day=p.get("cutoff_day"),
                    due_day=p.get("due_day"),
                )
            )
            return updated.id
        if command.action == "delete":
            await self.delete_credit_card.execute(
                DeleteCreditCardInputDTO(user_id=command.user_id, card_id=target)
            )
            return None
        raise unsupported(command)


@dataclass
class PocketActions:
    create_pocket: CreatePocketUseCase
    update_pocket: UpdatePocketUseCase
    delete_pocket: DeletePocketUseCase

    async def run(self, command: ActionCommand) -> str | None:
        p = command.payload
        target = command.target_id or ""
        if command.action == "create":
            created = await self.create_pocket.execute(
                CreatePocketInputDTO(
                    user_id=command.user_id,
                    account_id=p["account_id"],
                    name=p["name"],
                    amount=p.get("amount") or 0,
                )
            )
            return created.id
        if command.action == "update":
            # The module speaks one signed number: into the pocket is positive.
            move = (p.get("move_in") or 0) - (p.get("move_out") or 0)
            updated = await self.update_pocket.execute(
                UpdatePocketInputDTO(
                    user_id=command.user_id,
                    pocket_id=target,
                    name=p.get("name"),
                    move=move or None,
                )
            )
            return updated.id
        if command.action == "delete":
            await self.delete_pocket.execute(
                DeletePocketInputDTO(user_id=command.user_id, pocket_id=target)
            )
            return None
        raise unsupported(command)
