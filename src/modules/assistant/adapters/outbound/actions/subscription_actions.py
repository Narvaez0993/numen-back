from dataclasses import dataclass

from src.modules.assistant.adapters.outbound.actions.routing_action_executor import unsupported
from src.modules.assistant.application.ports.action_executor import ActionCommand
from src.modules.subscriptions.application.dto.subscription_commands import (
    CreateSubscriptionInputDTO,
    DeleteSubscriptionInputDTO,
    UpdateSubscriptionInputDTO,
)
from src.modules.subscriptions.application.use_cases.create_subscription import (
    CreateSubscriptionUseCase,
)
from src.modules.subscriptions.application.use_cases.delete_subscription import (
    DeleteSubscriptionUseCase,
)
from src.modules.subscriptions.application.use_cases.update_subscription import (
    UpdateSubscriptionUseCase,
)


@dataclass
class SubscriptionActions:
    """Recurring payments, through the same doors the Pagos fijos screen uses."""

    create_subscription: CreateSubscriptionUseCase
    update_subscription: UpdateSubscriptionUseCase
    delete_subscription: DeleteSubscriptionUseCase

    async def run(self, command: ActionCommand) -> str | None:
        p = command.payload
        if command.action == "create":
            created = await self.create_subscription.execute(
                CreateSubscriptionInputDTO(
                    user_id=command.user_id,
                    currency=command.currency,
                    today=command.today,
                    name=p["name"],
                    amount=p.get("amount"),
                    frequency=p["frequency"],
                    first_charge_on=p["first_charge_on"],
                    source_type=p["source_type"],
                    source_id=p["source_id"],
                    category_id=p.get("category_id"),
                    remind=p.get("remind"),
                )
            )
            return created.id

        target = command.target_id or ""
        if command.action == "delete":
            await self.delete_subscription.execute(
                DeleteSubscriptionInputDTO(user_id=command.user_id, subscription_id=target)
            )
            return None
        if command.action == "update":
            patch = UpdateSubscriptionInputDTO(
                user_id=command.user_id,
                currency=command.currency,
                today=command.today,
                subscription_id=target,
                name=p.get("name"),
                amount=p.get("amount"),
                # Present and empty is an answer: "it has no fixed amount any more".
                clear_amount="amount" in p and p["amount"] is None,
                frequency=p.get("frequency"),
                first_charge_on=p.get("first_charge_on"),
                source_type=p.get("source_type") if p.get("source_id") else None,
                source_id=p.get("source_id"),
                category_id=p.get("category_id"),
                clear_category="category_id" in p and p["category_id"] is None,
                remind=p.get("remind"),
            )
        elif command.action in ("pause", "resume"):
            patch = UpdateSubscriptionInputDTO(
                user_id=command.user_id,
                currency=command.currency,
                today=command.today,
                subscription_id=target,
                active=command.action == "resume",
            )
        else:
            raise unsupported(command)
        return (await self.update_subscription.execute(patch)).id
