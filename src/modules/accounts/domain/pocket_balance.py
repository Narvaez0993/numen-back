"""What a pocket has left and what its account has free — both derived, never stored.

A pocket is a partition of an account, so three numbers have to add up to one:
`account.balance == free + Σ (what each pocket still holds)`. Only the account's balance
is stored; everything else comes from it and from the expenses that name a pocket, which
is why a deleted or edited expense fixes the pockets on its own.

⚠️ A pocket that spent more than it was given (`balance < 0`) holds **nothing**, it does
not hold a negative amount: the excess already left the account's balance, so it already
came out of the free money. Counting the negative as a reserve would hand that money back
a second time and show more free than the account has.
"""

from collections.abc import Iterable


def pocket_balance(*, allocated: int, spent: int) -> int:
    """What the pocket has left. **Negative when it was overspent**, and reported that
    way: hiding the overshoot would show $0 to someone who already took the difference
    out of their free money."""
    return allocated - spent


def reserved(balances: Iterable[int]) -> int:
    """Money the pockets are holding back from the account: what each one has left, never
    below zero (see the module note)."""
    return sum(max(0, balance) for balance in balances)


def free_money(*, account_balance: int, balances: Iterable[int]) -> int:
    """The account's `free` — what is not set aside in any pocket. Can be negative when
    the account itself is overdrawn, and is reported as is."""
    return account_balance - reserved(balances)
