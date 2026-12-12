from dataclasses import dataclass, replace
from datetime import datetime
from typing import Literal
from uuid import UUID, uuid4

MovementType = Literal["expense", "income", "transfer"]
SourceType = Literal["account", "credit_card", "goal", "debt"]
CapturedVia = Literal["manual", "voice", "photo", "text", "recurring"]

ALLOWED_TYPES: frozenset[str] = frozenset({"expense", "income", "transfer"})
ALLOWED_SOURCE_TYPES: frozenset[str] = frozenset({"account", "credit_card", "goal", "debt"})
# What a REQUEST may name. `goal` and `debt` are deliberately absent: both are minted
# only by their owning module through its recorder port (the `subscription_id`
# precedent), and the HTTP schemas enforce it — the generic movement form can never
# write into a pocket, or into someone's IOU, by accident.
REQUEST_SOURCE_TYPES: frozenset[str] = frozenset({"account", "credit_card"})
ALLOWED_CAPTURED_VIA: frozenset[str] = frozenset({"manual", "voice", "photo", "text", "recurring"})
MAX_DESCRIPTION_LENGTH = 80
# Sanity bound for money in minor units, same as accounts.
MAX_AMOUNT = 10**15


@dataclass(frozen=True)
class SourceRef:
    """Where the money sits: an account, a credit card, a goal's pocket, or a debt.

    Several collections hold sources, so a reference needs both parts. Movements only
    ever carry the reference — resolving it is the ledger's job. `goal` and `debt` refs
    are valid **only as transfer endpoints**: a pocket holds set-aside money and a debt
    holds money someone owes, so nothing is spent or earned in either directly.

    A debt as an endpoint is what makes lending honest. Handing a friend $5.000 is not
    an expense — you swapped cash for a claim and are no poorer for it — so the money
    moves from an account into the debt and the month's spending does not budge. It
    becomes an expense only if the debt is written off, which is when the loss is real.
    """

    type: SourceType
    id: str


@dataclass(frozen=True)
class Movement:
    """A registered movement of money: expense, income or transfer.

    `amount` is always **positive** in the minor unit of `currency`; the sign is a
    consequence of `type`, never stored (a negative amount on an `expense` would
    be an impossible state we would have to validate anyway).

    `occurred_on` is a date without time (`YYYY-MM-DD`) — the day the user says it
    happened, immune to timezones. `created_at` is the instant we recorded it and
    breaks ties in the listing order.
    """

    id: str
    user_id: UUID
    type: MovementType
    description: str
    amount: int
    currency: str
    source: SourceRef
    destination: SourceRef | None
    category_id: str | None
    occurred_on: str
    captured_via: CapturedVia
    created_at: datetime
    subscription_id: str | None = None
    """Set only when a subscription's charge produced this movement.

    It is the whole "recurring" mechanism: the badge is **derived** from the link
    instead of a `tag` field that could disagree with it, and it is what stops a
    charge from being registered twice. Never accepted from a request body — only
    the subscriptions module sets it, through its own port.
    """
    pocket_id: str | None = None
    """The pocket of the source account this expense came out of, if the user said so.

    Only an **expense out of an account** can carry one (`ensure_pocket`): a pocket is a
    slice of an account, and a pocket's spending is nothing but the expenses that name
    it — which is why it is a plain id on the movement and not a second ledger. Deleting
    or editing the expense therefore fixes the pocket for free.
    """
    counts_in: str | None = None
    """`YYYY-MM`, only on an **income**: the month it counts in when that is the month
    **after** `occurred_on` (a salary paid on the 24th that is really next month's money).

    `occurred_on` never moves — the money is in the account from the real day, so balances
    ignore this. Only the income totals read it: the income counts as if it had arrived on
    the first day of that month. Absent on every older movement, which reads as `None`.
    """

    @classmethod
    def create(
        cls,
        *,
        user_id: UUID,
        type: MovementType,
        description: str,
        amount: int,
        currency: str,
        source: SourceRef,
        destination: SourceRef | None,
        category_id: str | None,
        occurred_on: str,
        captured_via: CapturedVia,
        created_at: datetime,
        subscription_id: str | None = None,
        pocket_id: str | None = None,
        counts_in: str | None = None,
    ) -> "Movement":
        return cls(
            id=str(uuid4()),
            user_id=user_id,
            type=type,
            description=description,
            amount=amount,
            currency=currency,
            source=source,
            destination=destination,
            category_id=category_id,
            occurred_on=occurred_on,
            captured_via=captured_via,
            created_at=created_at,
            subscription_id=subscription_id,
            pocket_id=pocket_id,
            counts_in=counts_in,
        )

    def deltas(self) -> tuple[tuple[SourceRef, int], ...]:
        """The money effect of this movement, as a change in position per source.

        This is the **whole cash-basis rule**, in one place:

        | type       | effect                                          |
        |------------|-------------------------------------------------|
        | `expense`  | source -amount                                  |
        | `income`   | source +amount                                  |
        | `transfer` | source -amount, destination +amount             |

        Whoever applies a delta translates it per source kind: an account moves
        its `balance` by the delta, a credit card moves its `debt` by the
        *opposite* (a positive delta always improves your position). Every
        cash-basis case falls out of that: a card charge raises debt, a card
        payment lowers debt and balance, a cash advance does the reverse, and a
        transfer between accounts leaves the net balance untouched.
        """
        if self.type == "expense":
            return ((self.source, -self.amount),)
        if self.type == "income":
            return ((self.source, self.amount),)
        # A transfer always has a destination (guaranteed by validation).
        assert self.destination is not None
        return ((self.source, -self.amount), (self.destination, self.amount))

    def reverted_deltas(self) -> tuple[tuple[SourceRef, int], ...]:
        """The deltas that undo this movement — used to edit or delete it."""
        return tuple((ref, -delta) for ref, delta in self.deltas())

    def with_updates(
        self,
        *,
        description: str | None = None,
        amount: int | None = None,
        source: SourceRef | None = None,
        destination: SourceRef | None = None,
        category_id: str | None = None,
        occurred_on: str | None = None,
        pocket_id: str | None = None,
        clear_pocket: bool = False,
        counts_in: str | None = None,
        clear_counts_in: bool = False,
    ) -> "Movement":
        """A new version of this movement. `type` never changes: switching an
        expense into a transfer is a different movement, not an edit.

        `None` means "leave it" everywhere, so taking a pocket **off** needs its own flag
        (`clear_pocket`): the same convention the other modules use to clear a nullable
        field (`clear_due_on`, `clear_target_date`); `counts_in` follows the same rule
        (`clear_counts_in`)."""
        kept_pocket = self.pocket_id if pocket_id is None else pocket_id
        return replace(
            self,
            description=self.description if description is None else description,
            amount=self.amount if amount is None else amount,
            source=self.source if source is None else source,
            destination=self.destination if destination is None else destination,
            category_id=self.category_id if category_id is None else category_id,
            occurred_on=self.occurred_on if occurred_on is None else occurred_on,
            pocket_id=None if clear_pocket else kept_pocket,
            counts_in=(
                None if clear_counts_in else (self.counts_in if counts_in is None else counts_in)
            ),
        )
