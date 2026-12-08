"""How a month is going against a cap the user set.

This is where the daily figure comes back, and the difference from the one that was
deleted is the whole point:

- **the allowance** was `(income - spent) / days_left` — the app turning the salary it
  found into a permission to spend;
- **the ceiling** is `(target - spent) / days_left` — the user's own limit spread over the
  days it still has to cover.

Both figures grow as the month runs out with money unspent, and that is worth being
straight about: on the 31st this one offers the whole remainder for a single day too. The
difference is not the shape of the division, it is **whose number is on top**. Spending up
to a limit the user set is by definition fine, so redistributing what is left of it is
information; doing the same with their income was the app inventing the limit. What the
ceiling can never do is exceed the cap, and it falls the moment they spend.

⚠️ Note that the ceiling divides by `days_left` **including today**, which is exactly the
input that broke the projection in `shared/domain/month_projection.py`. It is right here
and wrong there, and the reason is the question each one answers:

- the projection asks *"where does the month land"* -> the month has `total_days`, and
  since `days_elapsed` already counts today, adding `days_left` counts it twice (a
  31-day month came out as 32);
- the ceiling asks *"how much for today and what is left"* -> today is one of the days
  that still needs covering, so it belongs in the divisor. On the 31st, `days_left` is
  1 and the whole remainder is for today, which is correct.

Do not "fix" one to look like the other.
"""

from dataclasses import dataclass
from datetime import date, timedelta

from src.shared.domain.month_projection import MIN_DAYS_FOR_PROJECTION, project


@dataclass(frozen=True)
class CapProgress:
    """A cap and the month measured against it."""

    target: int
    spent: int
    remaining: int
    """`target - spent`. **Negative when the user went over**, and it is reported that
    way: a `max(0, ...)` here would show $0 left to someone already $300.000 past their
    cap, which is the moment they most need the truth."""
    used: float
    """`spent / target`, uncapped: `1.4` means 140% and the client draws the overflow."""
    per_day: int | None
    """The ceiling for each remaining day. `None` once the cap is spent — there is
    nothing left to divide, and a negative "per day" is not a thing."""
    projected: int | None
    """Where the month closes at the current rate. `None` in the first days, when a
    single bill would forecast a whole month of them."""
    over: int | None
    """How much past the cap the month would close. `None` when it closes inside it —
    the client shows an alert for a number, not for a zero."""
    runs_out_on: date | None = None
    """The day the cap is spent if the month keeps its current rate. `None` when the cap
    lasts the month, when there is no rate to speak of yet, or when it is already spent
    (`over` and a negative `remaining` already say that). See `runs_out_on`."""


def runs_out_on(
    *,
    spent: int,
    remaining: int,
    days_elapsed: int,
    total_days: int,
    today: date,
) -> date | None:
    """The day a cap runs out at the pace the month has had so far.

    It answers a different question than `over`: `over` says *how much* past the cap the
    month would close, this says *when* the money stops — which is what a person can act
    on ("a este ritmo se acaba el 11 dic" is a reason to slow down this week, while
    "te pasas por $180.000" is a number about a month that has not happened yet).

    Dec 8, $210.000 spent in 8 days and $90.000 left: the rate is $26.250 a day, the
    $90.000 last 3.43 of them, and **whole days** are what counts — the cap is gone on
    the 3rd day from today, `2026-12-11`. Done in integers (`remaining * elapsed //
    spent`) so the day never flips on a float's last digit.

    `None` in every case where a date would be a guess or a non-event:

    - **too young** (`MIN_DAYS_FOR_PROJECTION`, same bar as the projection): one dinner
      on the 2nd must not announce that the cap dies on the 5th;
    - **nothing spent**: no rate, and a division by zero;
    - **already spent**: the news is that it was spent, not when it will be;
    - **after the month's last day**: the cap lasts, and the client says so.
    """
    if days_elapsed < MIN_DAYS_FOR_PROJECTION or spent <= 0 or remaining <= 0:
        return None

    days_until_empty = remaining * days_elapsed // spent
    if days_until_empty > total_days - days_elapsed:
        return None
    return today + timedelta(days=days_until_empty)


def progress(
    *,
    target: int,
    spent: int,
    days_left: int,
    days_elapsed: int,
    total_days: int,
    today: date | None = None,
) -> CapProgress:
    """`days_left` includes today and is therefore never zero while the month is open
    (see `MonthPeriod`); `target` is positive by the entity's invariant.

    `today` is the caller's local day and is only needed to name the day the cap runs
    out: without it `runs_out_on` stays `None`, which keeps every caller that does not
    show that date exactly as it was."""
    remaining = target - spent
    projected = project(spent=spent, days_elapsed=days_elapsed, total_days=total_days)

    return CapProgress(
        target=target,
        spent=spent,
        remaining=remaining,
        used=spent / target,
        per_day=remaining // days_left if remaining > 0 else None,
        projected=projected,
        over=projected - target if projected is not None and projected > target else None,
        runs_out_on=(
            None
            if today is None
            else runs_out_on(
                spent=spent,
                remaining=remaining,
                days_elapsed=days_elapsed,
                total_days=total_days,
                today=today,
            )
        ),
    )
