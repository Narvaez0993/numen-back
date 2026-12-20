"""Tu semana v2 — six stories over domain-computed views, every sentence a template.

The coach's promise: real value, not vibes. A rough week points at a concrete fix
(raise the cap that broke, or cap what repeats most in the small purchases); a good
week earns a domain-verified treat. Last week's play comes back with its CURRENT
state — accountability the user can check against real objects.

1. `week_cover` — the week's total against a normal week (the last eight).
2. `week_days` — day by day, the heaviest day and its biggest expense.
3. `week_categories` — the top three, plus the week's small purchases.
4. `week_caps` — every cap at its pace (a one-off month is not projected).
5. `upcoming` — the charges of the coming week and what is left per day.
6. `week_play` — last week's play and this week's.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, Final

from src.modules.assistant.application.ports.accounts_reader import AccountsView
from src.modules.assistant.application.ports.budgets_reader import BudgetsView
from src.modules.assistant.application.ports.categories_reader import CategoryView
from src.modules.assistant.application.ports.goals_reader import GoalView
from src.modules.assistant.application.ports.movements_reader import (
    DaySpendView,
    MovementRowView,
    PeriodSummaryView,
)
from src.modules.assistant.application.ports.subscriptions_reader import UpcomingChargeView
from src.modules.assistant.application.services.corte_composer import (
    ComposedPlay,
    NamedCap,
    PlayDraft,
    compose_play,
    named_caps,
)
from src.modules.assistant.application.services.small_purchases import (
    small_purchases,
    small_threshold,
)
from src.modules.assistant.application.services.spending_averages import delta, normal_week
from src.modules.assistant.application.services.story_texts import (
    ES,
    Voice,
    capitalize,
    clip,
    day_and_month,
    join_names,
    label,
    lang_of,
    story_seed,
    weekday_name,
)
from src.modules.assistant.application.services.week_rules import (
    by_weekday,
    is_one_off,
    per_day_budget,
    top_day,
    top_movement,
    without_top,
)
from src.modules.assistant.domain.entities.agent_output import PLAY_APPLIED, Play
from src.modules.assistant.domain.periods import (
    add_days,
    month_bounds,
    round_to_nice,
    round_to_nice_down,
)
from src.modules.assistant.domain.slack import monthly_slack

WEEKLY_MIN_MOVEMENTS: Final[int] = 3
CAP_NEAR_USED: Final[float] = 0.8
NEAR_CAP_RAISE_FACTOR: Final[float] = 1.25
TREAT_FRACTION_OF_SLACK: Final[float] = 0.2
TOP_CATEGORIES: Final[int] = 3
WEEK_EQUAL_BAND: Final[float] = 0.05
SMALL_CAP_FRACTION: Final[float] = 0.9
SMALL_CAP_DAYS: Final[int] = 30
"""The small-purchases cap reads the last 30 days: a week is too short to rank habits."""
SMALL_CAP_MIN_COUNT: Final[int] = 3
UPCOMING_DAYS: Final[int] = 7


@dataclass(frozen=True)
class WeeklyFacts:
    """Everything the weekly coach may look at, frozen at composition time."""

    period: str
    currency: str
    """The user's home currency — required, never assumed."""
    week: PeriodSummaryView
    month_to_date: PeriodSummaryView
    category_names: Mapping[str, str]
    budgets: BudgetsView
    goals: tuple[GoalView, ...]
    treat_slack_fraction: float
    previous_plays: tuple[Play, ...] = field(default_factory=tuple)
    """Last week's proposals with their CURRENT states — the accountability."""
    today: str = ""
    """The day the review is written (a Monday in the sweep) — caps and money are
    read as of today, the week under review is already closed."""
    week_rows: tuple[MovementRowView, ...] = ()
    """The week's expenses, one by one."""
    window: tuple[MovementRowView, ...] = ()
    """Every expense of the 90 days ending on the week's last day."""
    history_days: tuple[DaySpendView, ...] = ()
    """The eight ISO weeks before this one, day by day, sparse."""
    month_rows: tuple[MovementRowView, ...] = ()
    """This month's expenses up to today — what a cap's month is made of."""
    charges: tuple[UpcomingChargeView, ...] = ()
    """Subscription charges from today until `until`."""
    until: str = ""
    """The last day the free money has to cover (see `week_rules.money_horizon`)."""
    accounts: AccountsView | None = None
    categories: tuple[CategoryView, ...] = ()
    tier: str = "free"
    category_caps_free_limit: int = 0
    language: str = ES
    user_key: str = ""

    @property
    def pending_charges(self) -> int:
        """Charges still queued THIS month (pending/scheduled only — settled money
        already lives inside `month_to_date.expense_total`, never count it twice)."""
        month_last = month_bounds(self.today[:7])[1] if self.today else ""
        return sum(c.amount for c in self.charges if c.due_on <= month_last)

    @property
    def category_icons(self) -> Mapping[str, str]:
        return {c.id: c.icon for c in self.categories}

    @property
    def threshold(self) -> int | None:
        return small_threshold(self.window, self.currency)

    def voice(self) -> Voice:
        return Voice(
            lang=lang_of(self.language),
            seed=story_seed(self.user_key, self.period),
            currency=self.currency,
        )


@dataclass(frozen=True)
class WeeklyComposition:
    slides: list[dict[str, Any]]
    plays: tuple[ComposedPlay, ...]


# --- the plays ------------------------------------------------------------------------


def _cap_play(facts: WeeklyFacts) -> PlayDraft | None:
    """The fix for the week's budget trouble: the most-broken cap first, then
    the one burning past 80% — raised to a number that can actually hold."""
    troubled = [c for c in facts.budgets.categories if c.used >= CAP_NEAR_USED]
    if not troubled:
        return None
    worst = max(troubled, key=lambda c: c.used)
    # `used >= 1` is the fact; budgets' `over` is a projection that stays null in
    # the first days of the month, so asking it would call a blown cap healthy.
    broken = worst.used >= 1
    target = (
        round_to_nice(worst.spent)
        if broken
        else round_to_nice(int(worst.target * NEAR_CAP_RAISE_FACTOR))
    )
    return PlayDraft(
        action="raise_category_cap",
        params={
            "budget_id": worst.id,
            "category_id": worst.category_id,
            "category_name": facts.category_names.get(worst.category_id, "?"),
            "current_target": worst.target,
            "target": target,
        },
    )


def _small_cap_play(facts: WeeklyFacts) -> PlayDraft | None:
    """No cap to fix → cap the uncapped category that repeats most among the small
    purchases of the last 30 days (3 of them at least), at 90 % of everything that
    category spent in those 30 days — its monthly spend — rounded down."""
    capped = {c.category_id for c in facts.budgets.categories}
    has_slot = facts.tier == "plus" or len(capped) < facts.category_caps_free_limit
    if not has_slot or not facts.week.date_to:
        return None
    since = add_days(facts.week.date_to, -(SMALL_CAP_DAYS - 1))
    recent = [r for r in facts.window if since <= r.occurred_on <= facts.week.date_to]
    small = small_purchases(recent, facts.threshold)
    counts: dict[str, int] = {}
    for row in small:
        if row.category_id is not None and row.category_id not in capped:
            counts[row.category_id] = counts.get(row.category_id, 0) + 1
    if not counts:
        return None
    category_id = min(counts, key=lambda cid: (-counts[cid], cid))
    if counts[category_id] < SMALL_CAP_MIN_COUNT:
        return None
    monthly = sum(r.amount for r in recent if r.type == "expense" and r.category_id == category_id)
    target = round_to_nice_down(int(monthly * SMALL_CAP_FRACTION))
    if target <= 0:
        return None
    return PlayDraft(
        action="set_category_cap",
        params={
            "category_id": category_id,
            "category_name": facts.category_names.get(category_id, "?"),
            "target": target,
            "linked_goal_id": None,
        },
        reason="small",
    )


def pick_goal_with_pace(goals: tuple[GoalView, ...]) -> GoalView | None:
    """The goal worth pacing: alive, unfinished, furthest along."""
    alive = [g for g in goals if not g.archived and not g.achieved]
    return max(alive, key=lambda g: g.pct) if alive else None


def pick_weekly_plays(facts: WeeklyFacts) -> tuple[PlayDraft, ...]:
    """0-3 moves, by priority. The treat NEVER shares a review with a cap play:
    "you broke a budget, treat yourself" is not coaching."""
    plays: list[PlayDraft] = []

    cap_play = _cap_play(facts) or _small_cap_play(facts)
    if cap_play:
        plays.append(cap_play)

    income = facts.month_to_date.income_total
    expense = facts.month_to_date.expense_total
    slack_base = monthly_slack(income, expense, facts.pending_charges, None)

    goal = pick_goal_with_pace(facts.goals)
    if goal is not None and goal.needed_per_month is not None and slack_base > 0:
        amount = round_to_nice_down(min(goal.needed_per_month, slack_base))
        if amount > 0:
            plays.append(
                PlayDraft(
                    action="contribute_goal",
                    params={"goal_id": goal.id, "goal_name": goal.name, "amount": amount},
                )
            )

    goal_needed = goal.needed_per_month if goal is not None else None
    slack_after_goal = monthly_slack(income, expense, facts.pending_charges, goal_needed)
    if cap_play is None and income > 0 and slack_after_goal > facts.treat_slack_fraction * income:
        treat = round_to_nice_down(int(slack_after_goal * TREAT_FRACTION_OF_SLACK))
        if treat > 0:
            plays.append(PlayDraft(action="treat", params={"amount": treat}))

    return tuple(plays)


# --- the stories ----------------------------------------------------------------------


def _week_cover(facts: WeeklyFacts, voice: Voice) -> dict[str, Any]:
    total = facts.week.expense_total
    normal = normal_week(facts.history_days)
    change = delta(total, normal)
    words = {"total": voice.money(total)}
    if change is None:
        text = voice.say("week_cover.first", **words)
    else:
        case = "equal" if abs(change) < WEEK_EQUAL_BAND else ("more" if change > 0 else "less")
        text = voice.say(f"week_cover.{case}", pct=voice.pct(change), **words)
    return {
        "type": "week_cover",
        "id": "week_cover",
        "total": total,
        "normal": normal,
        "delta_pct": change,
        "text": text,
    }


def _week_days(facts: WeeklyFacts, voice: Voice) -> dict[str, Any] | None:
    days = by_weekday(facts.week_rows)
    total = sum(days)
    if total <= 0:
        return None
    heaviest = top_day(days)
    movement = top_movement(facts.week_rows, heaviest)
    if movement is None:
        return None
    rest = without_top(total, movement)
    top_pct = round(days[heaviest] / total, 4)
    day = weekday_name(heaviest, voice.lang)
    words = {"day": day, "Day": capitalize(day), "pct": voice.pct(top_pct)}
    text = (
        voice.say(
            "week_days.with_top",
            label=clip(movement.label),
            without=voice.money(rest),
            **words,
        )
        if rest is not None
        else voice.say("week_days.plain", **words)
    )
    return {
        "type": "week_days",
        "id": "week_days",
        "by_day": list(days),
        "top_day": heaviest,
        "top_pct": top_pct,
        "top_movement": {
            "label": movement.label,
            "amount": movement.amount,
            "more": movement.more,
        },
        "without_top": rest,
        "text": text,
    }


def _week_categories(facts: WeeklyFacts, voice: Voice) -> dict[str, Any] | None:
    """The week's heaviest categories, unclassified included: money the user chose
    not to label is still money that left."""
    total = facts.week.expense_total
    ranked = sorted(
        (c for c in facts.week.by_category if c.spent > 0),
        key=lambda c: (-c.spent, c.category_id or ""),
    )[:TOP_CATEGORIES]
    if total <= 0 or not ranked:
        return None
    icons = facts.category_icons
    items: list[dict[str, Any]] = [
        {
            "category_id": row.category_id,
            "name": (
                facts.category_names.get(row.category_id, "?")
                if row.category_id
                else label("uncategorized", voice.lang)
            ),
            "icon": (icons.get(row.category_id) or None) if row.category_id else None,
            "amount": row.spent,
            "count": row.count,
            "pct": round(row.spent / total, 4),
        }
        for row in ranked
    ]
    small = small_purchases(facts.week_rows, facts.threshold)
    small_total = sum(r.amount for r in small)

    names = join_names([clip(i["name"]) for i in items], voice.lang)
    share = sum(i["amount"] for i in items) / total
    case = "one" if len(items) == 1 else "several"
    text = voice.say(f"week_categories.{case}", names=names, pct=voice.pct(share))
    if small:
        text += " " + voice.say(
            "week_categories.small", n=len(small), total=voice.money(small_total)
        )
    return {
        "type": "week_categories",
        "id": "week_categories",
        "items": items,
        "small_count": len(small),
        "small_total": small_total,
        "text": text,
    }


def _scope_rows(cap: NamedCap, rows: Sequence[MovementRowView]) -> list[MovementRowView]:
    if cap.scope == "category":
        return [r for r in rows if r.category_id == cap.ref_id]
    if cap.scope == "pocket":
        return [r for r in rows if r.pocket_id == cap.ref_id]
    return [r for r in rows if r.source_type == "account" and r.source_id == cap.ref_id]


def _week_caps(facts: WeeklyFacts, voice: Voice) -> dict[str, Any] | None:
    caps = named_caps(facts.budgets, facts.category_names, facts.accounts)
    if not caps:
        return None
    items: list[dict[str, Any]] = []
    for cap in caps:
        one_off = is_one_off(cap.spent, _scope_rows(cap, facts.month_rows))
        items.append(
            {
                "name": cap.name,
                "scope": cap.scope,
                "target": cap.target,
                "spent": cap.spent,
                "runs_out_on": None if one_off else cap.runs_out_on,
                # Said out loud, like the week's own «al día»: rounded down, never up.
                "per_day": None
                if one_off or cap.per_day is None
                else round_to_nice_down(cap.per_day),
                "one_off": one_off,
            }
        )

    def urgency(item: dict[str, Any]) -> tuple[int, str, float]:
        used = item["spent"] / max(item["target"], 1)
        if item["spent"] > item["target"]:
            return (0, "", -used)
        if item["runs_out_on"]:
            return (1, item["runs_out_on"], -used)
        return (2, "", -used)

    items.sort(key=urgency)
    first = items[0]
    name = clip(first["name"])
    if first["spent"] > first["target"]:
        text = voice.say("week_caps.over", name=name)
    elif first["runs_out_on"]:
        text = voice.say(
            "week_caps.runs_out", name=name, date=day_and_month(first["runs_out_on"], voice.lang)
        )
    else:
        text = voice.say("week_caps.fine")
    return {"type": "week_caps", "id": "week_caps", "items": items, "text": text}


def _upcoming(facts: WeeklyFacts, voice: Voice) -> dict[str, Any] | None:
    if facts.accounts is None or not facts.accounts.accounts or not facts.today:
        return None
    free_balance = sum(a.free for a in facts.accounts.accounts)
    until = facts.until or month_bounds(facts.today[:7])[1]
    per_day = per_day_budget(free_balance, facts.charges, facts.today, until)
    week_end = add_days(facts.today, UPCOMING_DAYS - 1)
    items: list[dict[str, Any]] = [
        {"name": c.subscription_name, "amount": c.amount, "due_on": c.due_on}
        for c in sorted(facts.charges, key=lambda c: (c.due_on, c.subscription_name))
        if c.due_on <= week_end
    ]
    words = {"per_day": voice.money(per_day), "until": day_and_month(until, voice.lang)}
    if per_day == 0:
        text = voice.say("upcoming.tight", **words)
    elif items:
        total = sum(i["amount"] for i in items)
        text = voice.say("upcoming.items", total=voice.money(total), **words)
    else:
        text = voice.say("upcoming.no_items", **words)
    return {
        "type": "upcoming",
        "id": "upcoming",
        "items": items,
        "free_balance": free_balance,
        "per_day": per_day,
        "until": until,
        "text": text,
    }


def _previous_play(plays: Sequence[Play]) -> Play | None:
    """Last week's play worth echoing: the one the user applied, else the first."""
    applied = [p for p in plays if p.status == PLAY_APPLIED]
    return applied[0] if applied else (plays[0] if plays else None)


def _week_play(
    facts: WeeklyFacts, plays: Sequence[ComposedPlay], voice: Voice
) -> dict[str, Any] | None:
    previous = _previous_play(facts.previous_plays)
    play_id = plays[0].id if plays else None
    if previous is None and play_id is None:
        return None
    if previous is None:
        case = "new_only"
    else:
        state = "applied" if previous.status == PLAY_APPLIED else "open"
        case = f"{state}_new" if play_id else f"{state}_only"
    return {
        "type": "week_play",
        "id": "week_play",
        "previous": (
            {"text": previous.text, "status": previous.status} if previous is not None else None
        ),
        "play_id": play_id,
        "text": voice.say(f"week_play.{case}"),
    }


def compose_weekly(facts: WeeklyFacts, plays: Sequence[tuple[str, PlayDraft]]) -> WeeklyComposition:
    """The six stories in order, `text` included; plays arrive with their minted ids
    so the last story can point at the first of them."""
    voice = facts.voice()
    composed = tuple(compose_play(play_id, draft, voice) for play_id, draft in plays)
    slides = [
        _week_cover(facts, voice),
        _week_days(facts, voice),
        _week_categories(facts, voice),
        _week_caps(facts, voice),
        _upcoming(facts, voice),
        _week_play(facts, composed, voice),
    ]
    return WeeklyComposition(slides=[s for s in slides if s is not None], plays=composed)
