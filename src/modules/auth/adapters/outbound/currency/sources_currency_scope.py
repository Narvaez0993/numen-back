from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any
from uuid import UUID

from beanie import Document

from src.modules.accounts.adapters.outbound.persistence.documents.account_document import (
    AccountDocument,
)
from src.modules.accounts.adapters.outbound.persistence.documents.credit_card_document import (
    CreditCardDocument,
)
from src.modules.accounts.adapters.outbound.persistence.documents.pocket_document import (
    PocketDocument,
)
from src.modules.budgets.adapters.outbound.persistence.documents.budget_document import (
    BudgetDocument,
)
from src.modules.debts.adapters.outbound.persistence.documents.debt_document import (
    DebtDocument,
)
from src.modules.debts.adapters.outbound.persistence.documents.shared_event_document import (
    SharedEventDocument,
)
from src.modules.goals.adapters.outbound.persistence.documents.goal_document import (
    GoalDocument,
)
from src.modules.loans.adapters.outbound.persistence.documents.loan_document import (
    LoanDocument,
)
from src.modules.movements.adapters.outbound.persistence.documents.movement_document import (
    MovementDocument,
)
from src.modules.subscriptions.adapters.outbound.persistence.documents.subscription_charge_document import (  # noqa: E501
    SubscriptionChargeDocument,
)
from src.modules.subscriptions.adapters.outbound.persistence.documents.subscription_document import (  # noqa: E501
    SubscriptionDocument,
)
from src.shared.adapters.outbound.persistence.mongo import current_session
from src.shared.domain.money import (
    is_supported_currency,
    rescale_fractional_minor_units,
    rescale_minor_units,
)


@dataclass(frozen=True)
class StampedCollection:
    """One collection whose amounts are denominated in the home currency.

    `amounts` are integer minor units; `fractional_amounts` are the few stored as
    non-integer minor units (a loan's figures); `embedded_fractional_amounts` maps a
    list field to the amount key inside each of its items. `labelled` says whether
    the document carries its own `currency` field to re-label.
    """

    document: type[Document]
    amounts: tuple[str, ...] = ()
    fractional_amounts: tuple[str, ...] = ()
    embedded_fractional_amounts: tuple[tuple[str, str], ...] = ()
    labelled: bool = True


# Everything that is *setup* in the home currency. Movements are history (they block
# the change instead); a debt's payments are movements too.
STAMPED_COLLECTIONS: tuple[StampedCollection, ...] = (
    StampedCollection(AccountDocument, amounts=("balance", "initial_balance")),
    StampedCollection(CreditCardDocument, amounts=("debt", "initial_debt", "limit")),
    StampedCollection(SubscriptionDocument, amounts=("amount",)),
    StampedCollection(SubscriptionChargeDocument, amounts=("amount",)),
    # Debts and goals are setup too: a ledger typed in the wrong currency is the
    # same onboarding mistake.
    StampedCollection(DebtDocument, amounts=("amount",)),
    StampedCollection(GoalDocument, amounts=("target",)),
    # These carry no `currency` of their own — they are in the home currency by
    # definition, so they follow it the same way.
    StampedCollection(PocketDocument, amounts=("allocated",), labelled=False),
    StampedCollection(BudgetDocument, amounts=("target",), labelled=False),
    StampedCollection(SharedEventDocument, amounts=("total",), labelled=False),
    StampedCollection(
        LoanDocument,
        fractional_amounts=("balance", "payment", "insurance", "extra_monthly"),
        embedded_fractional_amounts=(("prepayments", "amount"),),
        labelled=False,
    ),
)


def restamped_fields(
    raw: Mapping[str, Any], stamped: StampedCollection, previous: str, currency: str
) -> dict[str, Any]:
    """The fields of one stored document that change when the home currency goes
    from `previous` to `currency` — empty when nothing does.

    Amounts keep **the number the person typed** (see `rescale_minor_units`): the
    stored minor units move by the difference in exponents. A labelled document is
    read in the currency it says it is in, which is `previous` unless an older
    re-label left it out of step.
    """
    source = previous
    if stamped.labelled:
        own = raw.get("currency")
        if isinstance(own, str) and is_supported_currency(own):
            source = own
    changes: dict[str, Any] = {}
    if stamped.labelled and raw.get("currency") != currency:
        changes["currency"] = currency
    for name in stamped.amounts:
        value = raw.get(name)
        if value is None:
            continue
        rescaled = rescale_minor_units(int(value), source, currency)
        if rescaled != value:
            changes[name] = rescaled
    for name in stamped.fractional_amounts:
        value = raw.get(name)
        if value is None:
            continue
        rescaled_fraction = rescale_fractional_minor_units(float(value), source, currency)
        if rescaled_fraction != value:
            changes[name] = rescaled_fraction
    for list_name, key in stamped.embedded_fractional_amounts:
        items = raw.get(list_name) or []
        rescaled_items = [
            {
                **item,
                key: rescale_fractional_minor_units(float(item[key]), source, currency),
            }
            if item.get(key) is not None
            else dict(item)
            for item in items
        ]
        if rescaled_items != list(items):
            changes[list_name] = rescaled_items
    return changes


class SourcesCurrencyScope:
    """`CurrencyScope` over everything denominated in the home currency.

    **History is a movement**: something that already happened, at an amount the user
    typed on a day. Accounts, cards and subscriptions are *setup* — a balance the user
    entered minutes ago while picking the wrong currency is meant to be corrected, and
    blocking on it would trap the most common case ("I just finished onboarding and
    chose wrong").

    Writes go straight to the collections rather than through each module's
    repository: this re-labels a field and moves a decimal point, and loading, mapping
    and saving every entity through its hexagon would be slower and no safer. The
    arithmetic is done here, per document, because rounding half up is not something
    an `update_many` can say plainly — and a user with no movements has only a
    handful of documents.
    """

    async def has_history(self, user_id: UUID) -> bool:
        return await MovementDocument.find({"user_id": str(user_id)}).count() > 0

    async def restamp(self, user_id: UUID, previous: str, currency: str) -> None:
        session = current_session()
        criteria = {"user_id": str(user_id)}
        for stamped in STAMPED_COLLECTIONS:
            collection = stamped.document.get_pymongo_collection()
            stored = await collection.find(criteria, session=session).to_list()
            for raw in stored:
                changes = restamped_fields(raw, stamped, previous, currency)
                if changes:
                    await collection.update_one(
                        {"_id": raw["_id"]}, {"$set": changes}, session=session
                    )
