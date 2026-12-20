"""El Corte v2 — ten stories over domain-computed views, every sentence a template.

Every number in every slide comes from a reader and every word from `story_texts`:
nothing here calls a model. The playlist is adaptive — a story with nothing certain
to say does not play:

1. `month_line` — the month as a line, with up to two tracked months before it.
2. `income_vs_spend` — only when the month has income registered.
3. `categories` — the top three, against their own three-month average.
4. `small_purchases` — «lo hormiga», only when it is big enough to matter.
5. `weekdays` — the average cost of each weekday (the client plays the guessing game).
6. `caps` — only when the user has caps.
7. `fixed_charges` — what subscriptions charged this month.
8. `mode` — the month's mode, when one of the rules holds.
9. `next_month` — what next month already has committed, and the play.
10. `share` — the summary the share cards draw (never an amount).
"""

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any, Final

from src.modules.assistant.application.ports.accounts_reader import AccountsView
from src.modules.assistant.application.ports.budgets_reader import BudgetsView
from src.modules.assistant.application.ports.categories_reader import CategoryView
from src.modules.assistant.application.ports.goals_reader import GoalView
from src.modules.assistant.application.ports.movements_reader import (
    CategorySpendView,
    DaySpendView,
    MovementRowView,
    PeriodSummaryView,
)
from src.modules.assistant.application.ports.subscriptions_reader import (
    SubscriptionsView,
    UpcomingChargeView,
)
from src.modules.assistant.application.services.month_mode import (
    MANO_FIRME,
    MonthSignals,
    antojo_category_ids,
    mode_traits,
    pick_mode,
)
from src.modules.assistant.application.services.small_purchases import (
    SmallPurchasesStory,
    round_half_up,
    small_purchases,
    small_purchases_story,
    small_threshold,
)
from src.modules.assistant.application.services.spending_averages import (
    category_baselines,
    daily_series,
    delta,
    expense_baseline,
    tracked,
    weekday_averages,
    weekday_extremes,
    weekend_share,
)
from src.modules.assistant.application.services.story_texts import (
    ES,
    Voice,
    capitalize,
    clip,
    days_phrase,
    label,
    lang_of,
    play_text,
    story_seed,
    weekday_name,
)
from src.modules.assistant.domain.periods import (
    days_in_month,
    round_to_nice,
    round_to_nice_down,
    shift_month,
)

CORTE_MIN_MOVEMENTS: Final[int] = 3
MAX_CATEGORIES: Final[int] = 3
CAP_SUGGESTION_FRACTION: Final[float] = 0.9
LINE_MONTHS: Final[int] = 3
EQUAL_BAND: Final[float] = 0.03
"""Within ±3 % a month "spent about the same" as the one before."""
CATEGORY_MOVE: Final[float] = 0.10
"""A category "moved" when it is 10 % or more off its own average."""
INCOME_EVEN_BAND: Final[float] = 0.02
WEEKDAY_FLAT_RATIO: Final[float] = 1.5
MIN_SPENDING_WEEKDAYS: Final[int] = 2


@dataclass(frozen=True)
class PlayDraft:
    """A chosen move before it becomes a `Play` (the use case mints the id).
    `reason` only picks the sentence that explains it; it is never stored."""

    action: str
    params: Mapping[str, Any]
    reason: str | None = field(default=None, compare=False)


@dataclass(frozen=True)
class ComposedPlay:
    id: str
    draft: PlayDraft
    text: str


@dataclass(frozen=True)
class CorteFacts:
    """Everything the composer may look at, frozen. `budgets` was snapshotted at the
    LAST day of the period — the job runs in the next month, and asking budgets about
    "today" would answer about the wrong one."""

    period: str
    currency: str
    """The user's home currency. Required: a default here once hid a peso band
    behind every other currency."""
    summary: PeriodSummaryView
    previous_months: tuple[PeriodSummaryView, ...]
    """The three months before, newest first (`count == 0` means not tracked)."""
    days: tuple[DaySpendView, ...]
    """The month's spending day by day, sparse."""
    budgets: BudgetsView
    goals: tuple[GoalView, ...]
    tier: str
    category_caps_free_limit: int
    categories: tuple[CategoryView, ...] = ()
    previous_days: Mapping[str, tuple[DaySpendView, ...]] = field(default_factory=dict)
    """Day by day for the tracked months the line draws before this one, by period."""
    window: tuple[MovementRowView, ...] = ()
    """Every expense of the period and of the two months before — the small-purchase
    threshold and the per-movement stories read this."""
    accounts: AccountsView | None = None
    """Only to name pocket and account caps."""
    subscriptions: SubscriptionsView | None = None
    next_charges: tuple[UpcomingChargeView, ...] = ()
    """Subscription charges due in the month after the period."""
    language: str = ES
    user_key: str = ""

    @property
    def category_names(self) -> Mapping[str, str]:
        return {c.id: c.name for c in self.categories}

    @property
    def category_icons(self) -> Mapping[str, str]:
        return {c.id: c.icon for c in self.categories}

    @property
    def month_rows(self) -> tuple[MovementRowView, ...]:
        return tuple(r for r in self.window if r.occurred_on.startswith(self.period))

    @property
    def has_caps(self) -> bool:
        return bool(self.budgets.categories or self.budgets.pockets or self.budgets.accounts)

    def voice(self) -> Voice:
        return Voice(
            lang=lang_of(self.language),
            seed=story_seed(self.user_key, self.period),
            currency=self.currency,
        )


@dataclass(frozen=True)
class CorteComposition:
    slides: list[dict[str, Any]]
    plays: tuple[ComposedPlay, ...]


def pick_goal(facts: CorteFacts) -> GoalView | None:
    """The month's goal: the furthest-along pocket still in the game."""
    alive = [g for g in facts.goals if not g.archived]
    if not alive:
        return None
    return max(alive, key=lambda g: g.pct)


def pick_monthly_play(facts: CorteFacts) -> PlayDraft | None:
    """One move, chosen by priority. Create-vs-update is decided HERE: a raise
    carries the budget_id it will update, a set carries what it will create."""
    # Broken = `used >= 1`, NOT `over`: budgets' `over` is where the month is
    # PROJECTED to close, and it is null in the first days — a cap already blown
    # on the 1st would look healthy if we asked the projection.
    broken = [c for c in facts.budgets.categories if c.used >= 1]
    if broken:
        worst = max(broken, key=lambda c: c.used)
        return PlayDraft(
            action="raise_category_cap",
            params={
                "budget_id": worst.id,
                "category_id": worst.category_id,
                "category_name": facts.category_names.get(worst.category_id, "?"),
                "current_target": worst.target,
                "target": round_to_nice(worst.spent),
            },
        )

    capped = {c.category_id for c in facts.budgets.categories}
    has_slot = facts.tier == "plus" or len(capped) < facts.category_caps_free_limit
    uncapped = [
        c
        for c in facts.summary.by_category
        if c.category_id is not None and c.category_id not in capped
    ]
    if uncapped and has_slot:
        biggest = max(uncapped, key=lambda c: c.spent)
        target = round_to_nice_down(int(biggest.spent * CAP_SUGGESTION_FRACTION))
        if target > 0 and biggest.category_id is not None:
            goal = pick_goal(facts)
            return PlayDraft(
                action="set_category_cap",
                params={
                    "category_id": biggest.category_id,
                    "category_name": facts.category_names.get(biggest.category_id, "?"),
                    "target": target,
                    "linked_goal_id": goal.id if goal else None,
                },
                reason=None if facts.has_caps else "no_caps",
            )

    if facts.budgets.month is None and facts.summary.expense_total > 0:
        return PlayDraft(
            action="set_month_cap",
            params={"target": round_to_nice(facts.summary.expense_total)},
        )

    return None


def compose_play(play_id: str, draft: PlayDraft, voice: Voice) -> ComposedPlay:
    text = play_text(voice, draft.action, draft.params, draft.reason)
    return ComposedPlay(id=play_id, draft=draft, text=text)


# --- the stories ----------------------------------------------------------------------


def _line_periods(facts: CorteFacts) -> list[str]:
    """The months the line draws, oldest first: this one, plus the months right
    before it for as long as they were tracked (three at most)."""
    periods = [facts.period]
    for back, month in enumerate(facts.previous_months[: LINE_MONTHS - 1], start=1):
        if month.count == 0:
            break
        periods.insert(0, shift_month(facts.period, -back))
    return periods


def _month_line(facts: CorteFacts, voice: Voice) -> dict[str, Any]:
    periods = _line_periods(facts)
    totals = {facts.period: facts.summary.expense_total}
    for back, month in enumerate(facts.previous_months, start=1):
        totals[shift_month(facts.period, -back)] = month.expense_total
    days_of = {**facts.previous_days, facts.period: facts.days}
    months = [
        {
            "period": p,
            "total": totals[p],
            "daily": list(daily_series(days_of.get(p, ()), p)),
            "avg_per_day": round_half_up(totals[p] / days_in_month(p)),
        }
        for p in periods
    ]
    current = totals[facts.period]
    deltas = [
        {"period": p, "pct": pct}
        for p in periods[:-1]
        if (pct := delta(current, totals[p])) is not None
    ]

    words: dict[str, object] = {**voice.month_words(facts.period), "total": voice.money(current)}
    change = delta(current, totals[periods[-2]]) if len(periods) > 1 else None
    if change is None:
        text = voice.say("month_line.first" if len(periods) == 1 else "month_line.plain", **words)
    else:
        case = "equal" if abs(change) < EQUAL_BAND else ("more" if change > 0 else "less")
        prefix = "second_" if len(periods) == 2 else ""
        words |= voice.month_words(periods[-2], "prev")
        text = voice.say(f"month_line.{prefix}{case}", pct=voice.pct(change), **words)
    return {
        "type": "month_line",
        "id": "month_line",
        "months": months,
        "deltas": deltas,
        "text": text,
    }


def _income_vs_spend(facts: CorteFacts, voice: Voice) -> dict[str, Any] | None:
    income = facts.summary.income_total
    if income <= 0:
        return None
    expense = facts.summary.expense_total
    left = income - expense
    left_pct = round(left / income, 4)
    previous = facts.previous_months[0] if facts.previous_months else None
    previous_left_pct = (
        round((previous.income_total - previous.expense_total) / previous.income_total, 4)
        if previous is not None and previous.income_total > 0
        else None
    )

    amounts = {
        "income": voice.money(income),
        "expense": voice.money(expense),
        "left": voice.money(left),
        "over": voice.money(-left),
        "pct": voice.pct(left_pct),
    }
    if left_pct >= INCOME_EVEN_BAND:
        text = voice.say("income.saved", **amounts)
    elif left_pct <= -INCOME_EVEN_BAND:
        text = voice.say("income.over", **amounts)
    else:
        text = voice.say("income.even", **amounts)
    if previous_left_pct is not None and left_pct >= 0 and previous_left_pct >= 0:
        change = left_pct - previous_left_pct
        case = "same" if abs(change) < INCOME_EVEN_BAND else ("up" if change > 0 else "down")
        text += " " + voice.say(
            f"income.compare_{case}",
            prev_pct=voice.pct(previous_left_pct),
            **voice.month_words(shift_month(facts.period, -1), "prev"),
        )
    return {
        "type": "income_vs_spend",
        "id": "income_vs_spend",
        "income": income,
        "expense": expense,
        "left": left,
        "left_pct": left_pct,
        "previous_left_pct": previous_left_pct,
        "text": text,
    }


def _top_categories(facts: CorteFacts) -> list[CategorySpendView]:
    categorized = [c for c in facts.summary.by_category if c.category_id and c.spent > 0]
    return sorted(categorized, key=lambda c: (-c.spent, c.category_id or ""))[:MAX_CATEGORIES]


def _categories(facts: CorteFacts, voice: Voice) -> dict[str, Any] | None:
    top = _top_categories(facts)
    if not top:
        return None
    baselines = category_baselines(facts.previous_months)
    has_history = bool(tracked(facts.previous_months))
    names, icons = facts.category_names, facts.category_icons
    items: list[dict[str, Any]] = []
    for row in top:
        cid = row.category_id or ""
        average = baselines.get(cid, 0) if has_history else None
        items.append(
            {
                "category_id": cid,
                "name": names.get(cid, "?"),
                "icon": icons.get(cid) or None,
                "amount": row.spent,
                "avg_3m": average,
                "delta_pct": delta(row.spent, average),
            }
        )

    moved = [i for i in items if i["delta_pct"] is not None]
    grew = [i for i in moved if i["delta_pct"] >= CATEGORY_MOVE]
    shrank = [i for i in moved if i["delta_pct"] <= -CATEGORY_MOVE]
    if grew:
        star = max(grew, key=lambda i: float(i["delta_pct"]))
        text = voice.say(
            "categories.grew", name=clip(star["name"]), pct=voice.pct(star["delta_pct"])
        )
    elif shrank:
        star = min(shrank, key=lambda i: float(i["delta_pct"]))
        text = voice.say(
            "categories.shrank", name=clip(star["name"]), pct=voice.pct(star["delta_pct"])
        )
    else:
        star = items[0]
        text = voice.say(
            "categories.top", name=clip(star["name"]), amount=voice.money(star["amount"])
        )
    return {"type": "categories", "id": "categories", "items": items, "text": text}


def _small_story(facts: CorteFacts) -> SmallPurchasesStory | None:
    return small_purchases_story(
        facts.month_rows,
        threshold=small_threshold(facts.window, facts.currency),
        month_expense=facts.summary.expense_total,
        days_in_month=days_in_month(facts.period),
        category_names=facts.category_names,
    )


def _group_name(category_id: str | None, is_rest: bool, facts: CorteFacts, lang: str) -> str:
    if is_rest:
        return label("others", lang)
    if category_id is None:
        return label("uncategorized", lang)
    return facts.category_names.get(category_id, "?")


def _small_purchases(
    facts: CorteFacts, story: SmallPurchasesStory | None, voice: Voice
) -> dict[str, Any] | None:
    if story is None:
        return None
    groups = [
        {
            "name": _group_name(g.category_id, g.is_rest, facts, voice.lang),
            "count": g.count,
            "total": g.total,
        }
        for g in story.groups
    ]
    text = voice.say(
        "small.main",
        count=story.count,
        total=voice.money(story.total),
        threshold=voice.money(story.threshold),
        days=days_phrase(story.days_equiv, voice.lang),
    )
    repeated = None
    if story.top_repeated is not None:
        repeated = {
            "label": story.top_repeated.label,
            "count": story.top_repeated.count,
            "total": story.top_repeated.total,
        }
        text += " " + voice.say(
            "small.repeated", label=clip(story.top_repeated.label), n=story.top_repeated.count
        )
    return {
        "type": "small_purchases",
        "id": "small_purchases",
        "threshold": story.threshold,
        "count": story.count,
        "total": story.total,
        "days_equiv": story.days_equiv,
        "groups": groups,
        "top_repeated": repeated,
        "text": text,
    }


def _weekdays(facts: CorteFacts, voice: Voice) -> dict[str, Any] | None:
    averages = weekday_averages(facts.days, facts.period)
    if sum(1 for a in averages if a > 0) < MIN_SPENDING_WEEKDAYS:
        return None
    extremes = weekday_extremes(averages)
    lang = voice.lang
    top, low = extremes.top_day, extremes.low_day
    names = {
        "top": weekday_name(top, lang),
        "Top": capitalize(weekday_name(top, lang)),
        "top_plural": weekday_name(top, lang, plural=True),
        "Top_plural": capitalize(weekday_name(top, lang, plural=True)),
        "low_plural": weekday_name(low, lang, plural=True),
        "Low_plural": capitalize(weekday_name(low, lang, plural=True)),
    }
    if extremes.ratio is None:
        text = voice.say("weekdays.zero_low", **names)
    elif extremes.ratio < WEEKDAY_FLAT_RATIO:
        text = voice.say("weekdays.flat", **names)
    else:
        text = voice.say("weekdays.ratio", n=round_half_up(extremes.ratio), **names)
    return {
        "type": "weekdays",
        "id": "weekdays",
        "avg": list(averages),
        "top_day": top,
        "low_day": low,
        "ratio": extremes.ratio,
        "text": text,
    }


@dataclass(frozen=True)
class NamedCap:
    """A cap of any scope with its name resolved (budgets only travels with ids)."""

    name: str
    scope: str
    """`category` | `pocket` | `account` — the global ceiling is not a story."""
    target: int
    spent: int
    per_day: int | None
    runs_out_on: str | None
    ref_id: str
    """The category, pocket or account the cap watches."""


def named_caps(
    budgets: BudgetsView, category_names: Mapping[str, str], accounts: AccountsView | None
) -> list[NamedCap]:
    pocket_names: dict[str, str] = {}
    account_names: dict[str, str] = {}
    for account in accounts.accounts if accounts else ():
        account_names[account.id] = account.name
        pocket_names.update({p.id: p.name for p in account.pockets})
    caps = [
        NamedCap(
            category_names.get(c.category_id, "?"),
            "category",
            c.target,
            c.spent,
            c.per_day,
            c.runs_out_on,
            c.category_id,
        )
        for c in budgets.categories
    ]
    caps += [
        NamedCap(
            pocket_names.get(p.pocket_id, "?"),
            "pocket",
            p.target,
            p.spent,
            p.per_day,
            p.runs_out_on,
            p.pocket_id,
        )
        for p in budgets.pockets
    ]
    caps += [
        NamedCap(
            account_names.get(a.account_id, "?"),
            "account",
            a.target,
            a.spent,
            a.per_day,
            a.runs_out_on,
            a.account_id,
        )
        for a in budgets.accounts
    ]
    return caps


def _caps(facts: CorteFacts, voice: Voice) -> dict[str, Any] | None:
    caps = named_caps(facts.budgets, facts.category_names, facts.accounts)
    if not caps:
        return None
    items: list[dict[str, Any]] = [
        {
            "name": cap.name,
            "scope": cap.scope,
            "target": cap.target,
            "spent": cap.spent,
            "held": cap.spent <= cap.target,
            "over_by": max(0, cap.spent - cap.target),
        }
        for cap in caps
    ]
    held = sum(1 for i in items if i["held"])
    total = len(items)
    worst = max(items, key=lambda i: (i["over_by"], i["spent"] / max(i["target"], 1)))
    words = {
        "held": held,
        "total": total,
        "name": clip(worst["name"]),
        "over": voice.money(worst["over_by"]),
    }
    if total == 1:
        text = voice.say("caps.one_held" if held else "caps.one_over", **words)
    elif held == total:
        text = voice.say("caps.all_held", **words)
    elif held == 0:
        text = voice.say("caps.none", **words)
    else:
        text = voice.say("caps.some", **words)
    return {"type": "caps", "id": "caps", "items": items, "text": text}


def _fixed_total(facts: CorteFacts) -> int:
    return sum(r.amount for r in facts.month_rows if r.subscription_id)


def _fixed_charges(facts: CorteFacts, voice: Voice) -> dict[str, Any] | None:
    charges = [r for r in facts.month_rows if r.subscription_id]
    expense = facts.summary.expense_total
    if not charges or expense <= 0:
        return None
    known = {s.id: s for s in (facts.subscriptions.subscriptions if facts.subscriptions else ())}
    totals: dict[str, int] = {}
    typed: dict[str, str] = {}
    for row in sorted(charges, key=lambda r: r.occurred_on):
        sid = row.subscription_id or ""
        totals[sid] = totals.get(sid, 0) + row.amount
        typed[sid] = row.description.strip()
    items: list[dict[str, Any]] = [
        {
            "name": known[sid].name if sid in known else typed[sid],
            "amount": amount,
            # New = its very first charge (the schedule's anchor) fell in this month.
            "is_new": sid in known and known[sid].first_charge_on.startswith(facts.period),
        }
        for sid, amount in sorted(totals.items(), key=lambda kv: (-kv[1], kv[0]))
    ]
    monthly_total = sum(totals.values())
    pct_of_spend = round(monthly_total / expense, 4)
    words = {"monthly": voice.money(monthly_total), "pct": voice.pct(pct_of_spend)}
    new = [i for i in items if i["is_new"]]
    text = (
        voice.say("fixed.with_new", new=clip(new[0]["name"]), **words)
        if new
        else voice.say("fixed.plain", **words)
    )
    return {
        "type": "fixed_charges",
        "id": "fixed_charges",
        "monthly_total": monthly_total,
        "yearly_total": facts.subscriptions.yearly_total if facts.subscriptions else 0,
        "pct_of_spend": pct_of_spend,
        "items": items,
        "text": text,
    }


def month_signals(
    facts: CorteFacts, story: SmallPurchasesStory | None, caps: dict[str, Any] | None
) -> MonthSignals:
    expense = facts.summary.expense_total
    income = facts.summary.income_total
    averages = weekday_averages(facts.days, facts.period)
    baselines = category_baselines(facts.previous_months)
    antojos = antojo_category_ids(facts.categories)
    antojos_now = sum(c.spent for c in facts.summary.by_category if c.category_id in antojos)
    antojos_before = sum(v for cid, v in baselines.items() if cid in antojos)
    weekend = weekend_share(facts.days, expense)
    cap_items: list[dict[str, Any]] = caps["items"] if caps else []
    return MonthSignals(
        small_count=story.count if story else None,
        caps_total=len(cap_items),
        caps_held=sum(1 for i in cap_items if i["held"]),
        saved_pct=round((income - expense) / income, 4) if income > 0 else None,
        weekend_pct=round(weekend, 4) if weekend is not None else None,
        fixed_pct=round(_fixed_total(facts) / expense, 4) if expense > 0 else None,
        antojos_growth=delta(antojos_now, antojos_before) if antojos_now > 0 else None,
        expense_vs_average=delta(expense, expense_baseline(facts.previous_months)),
        top_day=weekday_extremes(averages).top_day if any(averages) else None,
        avg_per_day=round_half_up(expense / days_in_month(facts.period)),
    )


def _trait_text(key: str, value: float, signals: MonthSignals, voice: Voice) -> str:
    if key == "small_count":
        return voice.trait(key, n=int(value))
    if key == "caps_held":
        return voice.trait(key, held=int(value), total=signals.caps_total)
    if key == "top_day":
        day = weekday_name(int(value), voice.lang, plural=True)
        return voice.trait(key, Days=capitalize(day))
    if key == "avg_per_day":
        return voice.trait(key, amount=voice.money(int(value)))
    if key == "expense_vs_average":
        return voice.trait("expense_down" if value < 0 else "expense_up", pct=voice.pct(value))
    return voice.trait(key, pct=voice.pct(value))


_MODE_PCT: Final[Mapping[str, str]] = {
    "fin_de_semana": "weekend_pct",
    "piloto_automatico": "fixed_pct",
    "antojos": "antojos_growth",
    "ahorro": "expense_vs_average",
}


def _mode(signals: MonthSignals, mode: str | None, voice: Voice) -> dict[str, Any] | None:
    if mode is None:
        return None
    traits = mode_traits(mode, signals)
    if len(traits) < 3:
        return None
    if mode == MANO_FIRME and signals.saved_pct is not None:
        text = voice.say("mode.mano_firme_saved", pct=voice.pct(signals.saved_pct))
    elif mode in _MODE_PCT:
        text = voice.say(f"mode.{mode}", pct=voice.pct(getattr(signals, _MODE_PCT[mode])))
    else:
        text = voice.say(f"mode.{mode}")
    return {
        "type": "mode",
        "id": "mode",
        "key": mode,
        "traits": [
            {"key": key, "value": value, "text": _trait_text(key, value, signals, voice)}
            for key, value in traits
        ],
        "text": text,
    }


def _next_month(facts: CorteFacts, play_id: str | None, voice: Voice) -> dict[str, Any] | None:
    items: list[dict[str, Any]] = [
        {"name": c.subscription_name, "amount": c.amount, "due_on": c.due_on}
        for c in sorted(facts.next_charges, key=lambda c: (c.due_on, c.subscription_name))
    ]
    if not items and play_id is None:
        return None
    committed = sum(i["amount"] for i in items)
    words = voice.month_words(shift_month(facts.period, 1))
    text = (
        voice.say("next_month.items", total=voice.money(committed), **words)
        if items
        else voice.say("next_month.play_only", **words)
    )
    return {
        "type": "next_month",
        "id": "next_month",
        "committed_total": committed,
        "items": items,
        "play_id": play_id,
        "text": text,
    }


def _share(
    facts: CorteFacts, mode: str | None, signals: MonthSignals, voice: Voice
) -> dict[str, Any]:
    """What the share cards draw — percentages and words, never an amount."""
    expense = facts.summary.expense_total
    previous = facts.previous_months[0] if facts.previous_months else None
    headline = (
        delta(expense, previous.expense_total)
        if previous is not None and previous.count > 0
        else None
    )
    top3 = (
        [
            {
                "name": facts.category_names.get(c.category_id or "", "?"),
                "pct": round(c.spent / expense, 4),
            }
            for c in _top_categories(facts)
        ]
        if expense > 0
        else []
    )
    threshold = small_threshold(facts.window, facts.currency)
    return {
        "type": "share",
        "id": "share",
        "mode_key": mode,
        "headline_pct": headline,
        "top3": top3,
        "small_count": len(small_purchases(facts.month_rows, threshold)),
        "top_day": signals.top_day,
        "text": voice.say("share.main", **voice.month_words(facts.period)),
    }


def compose_corte(facts: CorteFacts, play: tuple[str, PlayDraft] | None) -> CorteComposition:
    """The playlist in narrative order, `text` included. Names are denormalized into
    the slides on purpose: a deleted category must not break July's story in October."""
    voice = facts.voice()
    story = _small_story(facts)
    caps = _caps(facts, voice)
    signals = month_signals(facts, story, caps)
    mode = pick_mode(signals) if facts.summary.expense_total > 0 else None
    mode_slide = _mode(signals, mode, voice)
    composed = compose_play(play[0], play[1], voice) if play else None

    slides = [
        _month_line(facts, voice),
        _income_vs_spend(facts, voice),
        _categories(facts, voice),
        _small_purchases(facts, story, voice),
        _weekdays(facts, voice),
        caps,
        _fixed_charges(facts, voice),
        mode_slide,
        _next_month(facts, composed.id if composed else None, voice),
        _share(facts, mode if mode_slide else None, signals, voice),
    ]
    return CorteComposition(
        slides=[s for s in slides if s is not None],
        plays=(composed,) if composed else (),
    )
