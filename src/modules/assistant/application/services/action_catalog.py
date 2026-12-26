"""Everything the agent can DO in the app, as data.

One table drives four things that must never drift apart: the JSON Schema of each
`manage_*` tool, the validation of what the model sends, the validation of what the
confirm card sends back, and the rows the card shows. Adding a capability is adding
an entry here plus the few lines of adapter that call the owning module's use case.

Nothing in this file is a business rule. Bounds here exist only so the model hears
about an impossible value while it can still fix it; the module that owns the thing
checks again at confirm, and its word is final.
"""

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date
from typing import Any, Final
from uuid import UUID

from src.modules.assistant.application.ports.accounts_reader import AccountsReader, AccountsView
from src.modules.assistant.application.ports.categories_reader import (
    CategoriesReader,
    CategoryView,
)
from src.modules.assistant.domain.entities.action_draft import ActionRow, RowValue
from src.shared.domain.money import to_minor_units
from src.shared.domain.remind import ALLOWED_REMINDS

TEXT: Final = "text"
MONEY: Final = "money"
DATE: Final = "date"
PERCENT: Final = "percent"
NUMBER: Final = "number"
BOOL: Final = "bool"
CHOICE: Final = "choice"

# What a field may point at. A reference travels as an id in the payload and as the
# thing's NAME in the card's rows — the person reads "Nequi", never a UUID.
SOURCE: Final = "source"
ACCOUNT: Final = "account"
CATEGORY: Final = "category"
EXPENSE_CATEGORY: Final = "expense_category"
POCKET: Final = "pocket"

_REMINDS: Final = tuple(sorted(ALLOWED_REMINDS))
_COLORS: Final = ("amber", "coral", "mint", "neutral", "pink", "purple")
_MAJOR_UNITS: Final = (
    "Major units, as the user speaks them. A magnitude word MULTIPLIES what comes "
    "before it: '25 mil' is 25000, '3 millones 800' is 3800000."
)


@dataclass(frozen=True)
class Field:
    name: str
    format: str
    description: str = ""
    choices: tuple[str, ...] = ()
    ref: str | None = None
    max_length: int = 80
    minimum: int | None = None
    maximum: int | None = None
    zero: bool = False
    """Money only: whether 0 is a value (a balance) or a mistake (a price)."""
    nullable: bool = False
    """Whether the card may answer "none" with an explicit null."""


@dataclass(frozen=True)
class Action:
    fields: tuple[str, ...] = ()
    """What this action reads. Anything else the model sends is ignored."""
    required: tuple[str, ...] = ()
    """What the model must bring — when absent it is told to ASK the user."""
    askable: tuple[str, ...] = ()
    """What the model must NOT ask or guess: absent, it lands in `missing` and the
    card asks with the person's own list in front of them."""
    targets: bool = True
    """Whether it acts on an existing thing (and so needs its id)."""
    changes: bool = False
    """An edit: it needs at least one field, or there is nothing to do."""


@dataclass(frozen=True)
class Entity:
    key: str
    tool: str
    id_arg: str
    description: str
    fields: Mapping[str, Field]
    actions: Mapping[str, Action]
    extra_args: Mapping[str, Mapping[str, Any]] = field(default_factory=dict)
    """Arguments that locate the target but are not fields of it."""


def _fields(*fields: Field) -> dict[str, Field]:
    return {f.name: f for f in fields}


_NAME = Field("name", TEXT, max_length=40)
_REMIND = Field(
    "remind",
    CHOICE,
    "How far ahead to remind, ONLY if the user said so.",
    choices=_REMINDS,
)

SUBSCRIPTION = Entity(
    key="subscription",
    tool="manage_subscription",
    id_arg="subscription_id",
    description=(
        "Create or change a RECURRING PAYMENT — a subscription or a bill that comes "
        "back every week, month or year ('recuérdame pagar el internet los 10', 'pago "
        "Netflix 30 mil cada mes', 'pausa el gimnasio', 'ya no pago HBO'). Take "
        "subscription_id from list_subscriptions. For update send ONLY what changes."
    ),
    fields=_fields(
        Field("name", TEXT, "What is paid, short: 'Internet', 'Netflix'.", max_length=40),
        Field(
            "amount",
            MONEY,
            _MAJOR_UNITS + " OMIT it when the user gave no amount — never guess and "
            "never ask: a payment with no amount is valid, it only reminds.",
            nullable=True,
        ),
        Field(
            "frequency",
            CHOICE,
            "Defaults to monthly on create ('los 10' = every month).",
            choices=("monthly", "weekly", "yearly"),
        ),
        Field(
            "first_charge_on",
            DATE,
            "The NEXT date it is due, computed from today in the context: 'los 10' "
            "said on the 17th is the 10th of next month; said on the 3rd, the 10th "
            "of this month.",
        ),
        Field(
            "source_id",
            TEXT,
            "Account or card id it is paid from, ONLY if the user said so. Omit it "
            "otherwise — never guess: the card asks.",
            ref=SOURCE,
        ),
        Field("category_id", TEXT, "An expense category id.", ref=EXPENSE_CATEGORY, nullable=True),
        _REMIND,
    ),
    actions={
        "create": Action(
            fields=(
                "name",
                "amount",
                "frequency",
                "first_charge_on",
                "source_id",
                "category_id",
                "remind",
            ),
            required=("name", "first_charge_on"),
            askable=("source_id",),
            targets=False,
        ),
        "update": Action(
            fields=(
                "name",
                "amount",
                "frequency",
                "first_charge_on",
                "source_id",
                "category_id",
                "remind",
            ),
            changes=True,
        ),
        "pause": Action(),
        "resume": Action(),
        "delete": Action(),
    },
)

CATEGORY_ENTITY = Entity(
    key="category",
    tool="manage_category",
    id_arg="category_id",
    description=(
        "Create, rename, recolor or delete a category. Ids come from the context "
        "catalog. The app's built-in categories cannot be changed; the user's own can."
    ),
    fields=_fields(
        _NAME,
        Field("flow", CHOICE, "What it classifies.", choices=("expense", "income")),
        Field("color", CHOICE, "Only if the user asked for one.", choices=_COLORS),
    ),
    actions={
        "create": Action(
            fields=("name", "flow", "color"), required=("name", "flow"), targets=False
        ),
        "update": Action(fields=("name", "color"), changes=True),
        "delete": Action(),
    },
)

ACCOUNT_ENTITY = Entity(
    key="account",
    tool="manage_account",
    id_arg="account_id",
    description=(
        "Create, rename, re-balance or delete an ACCOUNT (a bank account, a wallet "
        "like Nequi, or cash). Ids come from the context catalog. Credit cards have "
        "their own tool."
    ),
    fields=_fields(
        _NAME,
        Field(
            "kind",
            CHOICE,
            "debit = bank or wallet; cash = physical money.",
            choices=("cash", "debit"),
        ),
        Field(
            "balance",
            MONEY,
            _MAJOR_UNITS + " What it holds right now. On create, omit it if the user "
            "did not say (it starts at 0).",
            zero=True,
        ),
    ),
    actions={
        "create": Action(
            fields=("name", "kind", "balance"), required=("name", "kind"), targets=False
        ),
        "update": Action(fields=("name", "balance"), changes=True),
        "delete": Action(),
    },
)

CREDIT_CARD = Entity(
    key="credit_card",
    tool="manage_credit_card",
    id_arg="card_id",
    description=(
        "Create, edit or delete a CREDIT CARD. Ids come from the context catalog. A "
        "new card needs its limit and its cut-off day: if the user did not give "
        "them, ask."
    ),
    fields=_fields(
        _NAME,
        Field("limit", MONEY, _MAJOR_UNITS + " The card's credit limit."),
        Field("debt", MONEY, _MAJOR_UNITS + " What is owed on it right now.", zero=True),
        Field(
            "cutoff_day", NUMBER, "Day of the month the statement closes.", minimum=1, maximum=31
        ),
        Field("due_day", NUMBER, "Day of the month the payment is due.", minimum=1, maximum=31),
    ),
    actions={
        "create": Action(
            fields=("name", "limit", "debt", "cutoff_day", "due_day"),
            required=("name", "limit", "cutoff_day"),
            targets=False,
        ),
        "update": Action(fields=("name", "limit", "debt", "cutoff_day", "due_day"), changes=True),
        "delete": Action(),
    },
)

POCKET_ENTITY = Entity(
    key="pocket",
    tool="manage_pocket",
    id_arg="pocket_id",
    description=(
        "Create, rename, fill, empty or delete a POCKET (bolsillo): money set aside "
        "INSIDE an account. Pocket ids come from get_accounts_overview. Not a savings "
        "goal — those have manage_goal."
    ),
    fields=_fields(
        _NAME,
        Field(
            "account_id",
            TEXT,
            "The account it lives in, ONLY if the user said so. Omit it otherwise: the card asks.",
            ref=ACCOUNT,
        ),
        Field("amount", MONEY, _MAJOR_UNITS + " What it starts with (0 if not said).", zero=True),
        Field("move_in", MONEY, _MAJOR_UNITS + " Money to move from the account INTO the pocket."),
        Field("move_out", MONEY, _MAJOR_UNITS + " Money to give BACK to the account."),
    ),
    actions={
        "create": Action(
            fields=("name", "account_id", "amount"),
            required=("name",),
            askable=("account_id",),
            targets=False,
        ),
        "update": Action(fields=("name", "move_in", "move_out"), changes=True),
        "delete": Action(),
    },
)

BUDGET = Entity(
    key="budget",
    tool="manage_budget",
    id_arg="budget_id",
    description=(
        "Set, change or remove a spending cap (tope). scope 'global' is the cap for "
        "the whole month; 'category', 'pocket' and 'account' cap one of those and "
        "need its id. 'set' creates the cap or changes its number if it already "
        "exists — you do not need to know which."
    ),
    fields=_fields(
        Field("scope", CHOICE, choices=("account", "category", "global", "pocket")),
        Field("category_id", TEXT, "Required when scope is category.", ref=EXPENSE_CATEGORY),
        Field("pocket_id", TEXT, "Required when scope is pocket.", ref=POCKET),
        Field("account_id", TEXT, "Required when scope is account.", ref=ACCOUNT),
        Field("target", MONEY, _MAJOR_UNITS + " The cap for the month."),
    ),
    actions={
        "set": Action(
            fields=("scope", "category_id", "pocket_id", "account_id", "target"),
            required=("scope", "target"),
            targets=False,
        ),
        "remove": Action(
            fields=("scope", "category_id", "pocket_id", "account_id"),
            required=("scope",),
            targets=False,
        ),
    },
)

GOAL = Entity(
    key="goal",
    tool="manage_goal",
    id_arg="goal_id",
    description=(
        "Create, edit, archive, reopen or delete a SAVINGS GOAL (meta), and move "
        "money into it (contribute) or out of it (withdraw). Take goal_id from "
        "get_goals_snapshot."
    ),
    fields=_fields(
        _NAME,
        Field("target", MONEY, _MAJOR_UNITS + " How much the goal needs."),
        Field("target_date", DATE, "Only if the user gave a deadline.", nullable=True),
        Field("amount", MONEY, _MAJOR_UNITS + " How much to contribute or withdraw."),
        Field(
            "account_id",
            TEXT,
            "The account the money leaves (contribute) or lands in (withdraw), ONLY "
            "if the user said so. Omit it otherwise — never guess: the card asks.",
            ref=ACCOUNT,
        ),
    ),
    actions={
        "create": Action(
            fields=("name", "target", "target_date"), required=("name", "target"), targets=False
        ),
        "update": Action(fields=("name", "target", "target_date"), changes=True),
        "archive": Action(),
        "reopen": Action(),
        "delete": Action(),
        "contribute": Action(
            fields=("amount", "account_id"), required=("amount",), askable=("account_id",)
        ),
        "withdraw": Action(
            fields=("amount", "account_id"), required=("amount",), askable=("account_id",)
        ),
    },
)

_RATE = "As a percentage number: 11.2 means 11,2 % effective annual (E.A.). Never a fraction."
LOAN = Entity(
    key="loan",
    tool="manage_loan",
    id_arg="loan_id",
    description=(
        "Create, edit or delete a BANK LOAN (mortgage, car, personal), or match its "
        "balance to what the bank says today (adjust_balance, fixed-rate loans "
        "only). Take loan_id from get_loans_snapshot. A new loan needs its name, "
        "what is owed today, the rate, the monthly payment and the pay day: ask for "
        "whatever is missing. Recording a one-off extra payment and simulating one "
        "live on the loan's own screen (navigate to /loans)."
    ),
    fields=_fields(
        _NAME,
        Field("bank", TEXT, max_length=40),
        Field(
            "kind",
            CHOICE,
            "fixed = fixed rate (default); uvr = UVR mortgage.",
            choices=("fixed", "uvr"),
        ),
        Field("rate_ea", PERCENT, _RATE),
        Field("inflation_ea", PERCENT, "UVR only: the yearly inflation assumed. " + _RATE),
        Field("balance", MONEY, _MAJOR_UNITS + " What is owed TODAY.", zero=True),
        Field("payment", MONEY, _MAJOR_UNITS + " The monthly payment, insurance apart."),
        Field("insurance", MONEY, _MAJOR_UNITS + " Monthly insurance, if known.", zero=True),
        Field("pay_day", NUMBER, "Day of the month it is paid.", minimum=1, maximum=31),
        Field(
            "extra_monthly",
            MONEY,
            _MAJOR_UNITS + " What the user adds on top EVERY month by choice (0 stops it).",
            zero=True,
        ),
        _REMIND,
    ),
    actions={
        "create": Action(
            fields=(
                "name",
                "bank",
                "kind",
                "rate_ea",
                "inflation_ea",
                "balance",
                "payment",
                "insurance",
                "pay_day",
                "extra_monthly",
                "remind",
            ),
            required=("name", "balance", "rate_ea", "payment", "pay_day"),
            targets=False,
        ),
        "update": Action(
            fields=(
                "name",
                "bank",
                "rate_ea",
                "inflation_ea",
                "payment",
                "insurance",
                "pay_day",
                "extra_monthly",
                "remind",
            ),
            changes=True,
        ),
        "adjust_balance": Action(fields=("balance",), required=("balance",)),
        "delete": Action(),
    },
)

MOVEMENT = Entity(
    key="movement",
    tool="manage_movement",
    id_arg="movement_id",
    description=(
        "Edit or delete a movement that is ALREADY registered ('ese almuerzo fue 30 "
        "mil, no 25', 'borra el taxi de ayer'). Find it first with search_movements "
        "or list_recent_movements and pass its id AND its date. To register a new "
        "one use stage_movement_draft instead. A movement's type cannot change."
    ),
    fields=_fields(
        Field("description", TEXT, max_length=80),
        Field("amount", MONEY, _MAJOR_UNITS),
        Field("category_id", TEXT, "A category id of the movement's own flow.", ref=CATEGORY),
        Field("occurred_on", DATE, "The corrected date. Never in the future."),
        Field("source_id", TEXT, "The corrected account or card id.", ref=SOURCE),
    ),
    actions={
        "update": Action(
            fields=("description", "amount", "category_id", "occurred_on", "source_id"),
            changes=True,
        ),
        "delete": Action(),
    },
    extra_args={
        "movement_date": {
            "type": "string",
            "pattern": "^\\d{4}-\\d{2}-\\d{2}$",
            "description": "The movement's CURRENT date (occurred_on), as the read tool gave it.",
        }
    },
)

REMINDER_SETTINGS = Entity(
    key="reminder_settings",
    tool="manage_reminder_settings",
    id_arg="",
    description=(
        "Change the user's payment-reminder settings: turn them on or off, the hour "
        "they arrive, and the default notice for new recurring payments. Turning "
        "them on also needs the phone's notification permission, which only the "
        "app can ask for (Perfil > Avisos de pagos, route /payment-reminders)."
    ),
    fields=_fields(
        Field("enabled", BOOL),
        Field("hour", NUMBER, "Hour of the user's day, 0-23 (8 = 8 a.m.).", minimum=0, maximum=23),
        Field("default_remind", CHOICE, choices=_REMINDS),
    ),
    actions={
        "update": Action(fields=("enabled", "hour", "default_remind"), targets=False, changes=True),
    },
)

DEBT = Entity(
    key="debt",
    tool="manage_debt",
    id_arg="debt_id",
    description=(
        "Change a debt between the user and a PERSON that already exists: correct "
        "its amount, deadline or note, delete it, write it off as lost (write_off) "
        "or reopen it. Take debt_id from get_debts_snapshot. To open a new debt use "
        "stage_debt_draft; to record a repayment use stage_debt_payment_draft."
    ),
    fields=_fields(
        Field("amount", MONEY, _MAJOR_UNITS + " The corrected total of the debt."),
        Field("due_on", DATE, nullable=True),
        Field("note", TEXT, max_length=80, nullable=True),
    ),
    actions={
        "update": Action(fields=("amount", "due_on", "note"), changes=True),
        "delete": Action(),
        "write_off": Action(),
        "reopen": Action(),
    },
)

ENTITIES: Final[tuple[Entity, ...]] = (
    SUBSCRIPTION,
    CATEGORY_ENTITY,
    ACCOUNT_ENTITY,
    CREDIT_CARD,
    POCKET_ENTITY,
    BUDGET,
    GOAL,
    LOAN,
    MOVEMENT,
    REMINDER_SETTINGS,
    DEBT,
)
BY_KEY: Final[dict[str, Entity]] = {entity.key: entity for entity in ENTITIES}
BY_TOOL: Final[dict[str, Entity]] = {entity.tool: entity for entity in ENTITIES}
ACTION_TOOLS: Final[frozenset[str]] = frozenset(BY_TOOL)


def tool_properties(entity: Entity) -> dict[str, Any]:
    """The JSON Schema properties of the entity's tool, straight from the table."""
    properties: dict[str, Any] = {
        "action": {"type": "string", "enum": sorted(entity.actions)},
    }
    if entity.id_arg and any(action.targets for action in entity.actions.values()):
        properties[entity.id_arg] = {
            "type": "string",
            "description": "The existing one to act on. Required unless creating. Never invent it.",
        }
    properties.update(entity.extra_args)
    for spec in entity.fields.values():
        if spec.name == entity.id_arg:
            continue
        properties[spec.name] = _schema_of(spec)
    return properties


def _schema_of(spec: Field) -> dict[str, Any]:
    schema: dict[str, Any]
    if spec.format == MONEY:
        schema = {"type": ["number", "string"]}
    elif spec.format == DATE:
        schema = {"type": "string", "pattern": "^\\d{4}-\\d{2}-\\d{2}$"}
    elif spec.format == PERCENT:
        schema = {"type": "number"}
    elif spec.format == NUMBER:
        schema = {"type": "integer"}
        if spec.minimum is not None:
            schema["minimum"] = spec.minimum
        if spec.maximum is not None:
            schema["maximum"] = spec.maximum
    elif spec.format == BOOL:
        schema = {"type": "boolean"}
    elif spec.format == CHOICE:
        schema = {"type": "string", "enum": list(spec.choices)}
    else:
        schema = {"type": "string"}
        if spec.ref is None:
            schema["maxLength"] = spec.max_length
    if spec.description:
        schema["description"] = spec.description
    return schema


def parse_said(spec: Field, raw: Any, currency: str) -> Any:
    """A value as the MODEL sends it: money in major units, a rate as a percentage."""
    if spec.format == MONEY:
        return _money(spec, to_minor_units(str(raw), currency))
    if spec.format == PERCENT:
        return _rate(spec, float(raw) / 100)
    return _plain(spec, raw)


def parse_answer(spec: Field, raw: Any) -> Any:
    """A value as the CARD sends it: already raw — money in minor units, a rate as a
    fraction. `None` is an answer only where the field may be empty."""
    if raw is None:
        if not spec.nullable:
            raise ValueError(f"{spec.name} cannot be empty")
        return None
    if spec.format == MONEY:
        if isinstance(raw, bool) or not isinstance(raw, int):
            raise ValueError(f"{spec.name} must be an integer in minor units")
        return _money(spec, raw)
    if spec.format == PERCENT:
        if isinstance(raw, bool) or not isinstance(raw, int | float):
            raise ValueError(f"{spec.name} must be a number")
        return _rate(spec, float(raw))
    return _plain(spec, raw)


def _money(spec: Field, amount: int) -> int:
    if amount < 0 or (amount == 0 and not spec.zero):
        raise ValueError(f"{spec.name} must be {'zero or more' if spec.zero else 'positive'}")
    return amount


def _rate(spec: Field, rate: float) -> float:
    if not 0 <= rate <= 5:
        raise ValueError(f"{spec.name} is out of range")
    return round(rate, 6)


def _plain(spec: Field, raw: Any) -> Any:
    if spec.format == BOOL:
        if not isinstance(raw, bool):
            raise ValueError(f"{spec.name} must be true or false")
        return raw
    if spec.format == NUMBER:
        if isinstance(raw, bool):
            raise ValueError(f"{spec.name} must be a whole number")
        number = int(raw)
        if (spec.minimum is not None and number < spec.minimum) or (
            spec.maximum is not None and number > spec.maximum
        ):
            raise ValueError(f"{spec.name} must be between {spec.minimum} and {spec.maximum}")
        return number
    if not isinstance(raw, str):
        raise ValueError(f"{spec.name} must be text")
    if spec.format == DATE:
        return date.fromisoformat(raw).isoformat()
    if spec.format == CHOICE:
        if raw not in spec.choices:
            raise ValueError(f"{spec.name} must be one of {list(spec.choices)}")
        return raw
    text = " ".join(raw.split())
    if not text:
        raise ValueError(f"{spec.name} cannot be empty")
    if spec.ref is None and len(text) > spec.max_length:
        raise ValueError(f"{spec.name} too long (max {spec.max_length} characters)")
    return text


@dataclass
class RefCatalog:
    """The person's own things a field may point at, read at most once per use."""

    accounts_reader: AccountsReader
    categories_reader: CategoriesReader
    user_id: UUID
    currency: str
    _accounts: AccountsView | None = None
    _categories: tuple[CategoryView, ...] | None = None

    async def accounts(self) -> AccountsView:
        if self._accounts is None:
            self._accounts = await self.accounts_reader.overview(self.user_id, self.currency)
        return self._accounts

    async def categories(self) -> tuple[CategoryView, ...]:
        if self._categories is None:
            self._categories = await self.categories_reader.all(self.user_id)
        return self._categories

    async def source_type(self, source_id: str) -> str | None:
        view = await self.accounts()
        if any(account.id == source_id for account in view.accounts):
            return "account"
        if any(card.id == source_id for card in view.credit_cards):
            return "credit_card"
        return None

    async def find(self, ref: str, value: str) -> str | None:
        """The name of what `value` points at, or `None` when it points at nothing."""
        if ref in (CATEGORY, EXPENSE_CATEGORY):
            for category in await self.categories():
                if category.id == value and (ref == CATEGORY or category.flow == "expense"):
                    return category.name
            return None
        view = await self.accounts()
        if ref in (ACCOUNT, SOURCE):
            for account in view.accounts:
                if account.id == value:
                    return account.name
        if ref == SOURCE:
            for card in view.credit_cards:
                if card.id == value:
                    return card.name
        if ref == POCKET:
            for account in view.accounts:
                for pocket in account.pockets:
                    if pocket.id == value:
                        return pocket.name
        return None

    async def name_of(self, spec: Field, value: str) -> str:
        """Strict: an id that points at nothing is an error the caller can fix."""
        assert spec.ref is not None
        name = await self.find(spec.ref, value)
        if name is None:
            raise ValueError(f"unknown {spec.name}: {value!r} — use an id the user really has")
        return name

    async def shown(self, spec: Field, value: Any) -> RowValue:
        """A value as a card row carries it: references by name, the rest raw."""
        if value is None or spec.ref is None:
            return value  # type: ignore[no-any-return]
        return await self.find(spec.ref, str(value)) or "?"


async def with_source_type(payload: dict[str, Any], refs: RefCatalog) -> None:
    """A source is an id AND a kind; the kind is ours to know, never the caller's."""
    if payload.get("source_id") is not None:
        payload["source_type"] = await refs.source_type(str(payload["source_id"]))


def missing_of(action: Action, payload: Mapping[str, Any]) -> tuple[str, ...]:
    return tuple(name for name in action.askable if payload.get(name) is None)


async def answered_rows(
    entity: Entity,
    rows: tuple[ActionRow, ...],
    answers: Mapping[str, Any],
    refs: RefCatalog,
) -> tuple[ActionRow, ...]:
    """The card's rows after its answers: an answered field shows what was answered."""
    updated = list(rows)
    for name, value in answers.items():
        spec = entity.fields[name]
        shown = await refs.shown(spec, value)
        index = next((i for i, row in enumerate(updated) if row.field == name), None)
        if index is None:
            updated.append(ActionRow(field=name, before=None, after=shown, format=spec.format))
        else:
            row = updated[index]
            updated[index] = ActionRow(
                field=name, before=row.before, after=shown, format=row.format
            )
    return tuple(updated)
