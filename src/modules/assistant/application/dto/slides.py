"""The stories' payload, v2 — `{version: 2, slides: [...]}` for both output kinds.

One discriminated union per kind (El Corte's ten stories, Tu semana's six), so a
weekly slide can never land in a Corte. Every model forbids extra fields and the
payload is validated at write time: a slide is a frozen snapshot (numbers baked,
template text baked) and the client calculates nothing.

Conventions the client relies on:
- money is an integer in the currency's minor unit;
- every `*_pct` is a FRACTION (0.19 = 19 %), signed when it is a change
  (-0.12 = 12 % less), rounded to 4 decimals;
- weekdays are indexes 0 = Monday … 6 = Sunday, and every `number[7]` is in that order;
- dates are `YYYY-MM-DD`, months `YYYY-MM`.

Names are denormalized on purpose: if the category is deleted in October, the July
Corte neither lies nor breaks. The only living references are `play_id`s, which point
inside the same output's `plays` and travel in the same response.
"""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter

MAX_SLIDE_TEXT = 300
PAYLOAD_VERSION = 2

Weekday = Annotated[int, Field(ge=0, le=6)]
CapScope = Literal["category", "pocket", "account"]
ModeKey = Literal[
    "hormiga", "mano_firme", "fin_de_semana", "piloto_automatico", "antojos", "ahorro"
]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class _Slide(_Strict):
    id: str
    text: str = Field(min_length=1, max_length=MAX_SLIDE_TEXT)


# --- El Corte -------------------------------------------------------------------------


class LineMonth(_Strict):
    period: str
    total: int
    daily: list[int]
    """Raw spend per calendar day (index 0 = the 1st), zeros included; the client
    smooths the line."""
    avg_per_day: int


class MonthDelta(_Strict):
    period: str
    pct: float
    """This month against `period`."""


class MonthLineSlide(_Slide):
    type: Literal["month_line"]
    months: list[LineMonth] = Field(min_length=1, max_length=3)
    """Oldest first; the last one is the month under review."""
    deltas: list[MonthDelta]


class IncomeVsSpendSlide(_Slide):
    type: Literal["income_vs_spend"]
    income: int
    expense: int
    left: int
    """Negative when more went out than came in."""
    left_pct: float
    previous_left_pct: float | None


class CategoryItem(_Strict):
    category_id: str
    name: str
    icon: str | None
    amount: int
    avg_3m: int | None
    """Mean over the tracked months before; `None` without history."""
    delta_pct: float | None


class CategoriesSlide(_Slide):
    type: Literal["categories"]
    items: list[CategoryItem] = Field(min_length=1, max_length=3)


class SmallGroup(_Strict):
    name: str
    count: int
    total: int


class TopRepeated(_Strict):
    label: str
    count: int
    total: int


class SmallPurchasesSlide(_Slide):
    type: Literal["small_purchases"]
    threshold: int
    count: int
    total: int
    days_equiv: int
    groups: list[SmallGroup] = Field(min_length=1, max_length=4)
    top_repeated: TopRepeated | None


class WeekdaysSlide(_Slide):
    type: Literal["weekdays"]
    avg: list[int] = Field(min_length=7, max_length=7)
    top_day: Weekday
    low_day: Weekday
    ratio: float | None
    """`avg[top_day] / avg[low_day]`; `None` when the low day costs nothing."""


class CapItem(_Strict):
    name: str
    scope: CapScope
    target: int
    spent: int
    held: bool
    over_by: int
    """0 when it held."""


class CapsSlide(_Slide):
    type: Literal["caps"]
    items: list[CapItem] = Field(min_length=1)


class FixedChargeItem(_Strict):
    name: str
    amount: int
    is_new: bool


class FixedChargesSlide(_Slide):
    type: Literal["fixed_charges"]
    monthly_total: int
    """What subscriptions actually charged in the month."""
    yearly_total: int
    """The subscriptions' own yearly figure (active ones, every frequency normalized)."""
    pct_of_spend: float
    items: list[FixedChargeItem] = Field(min_length=1)


class Trait(_Strict):
    key: str
    value: int | float
    text: str


class ModeSlide(_Slide):
    type: Literal["mode"]
    key: ModeKey
    traits: list[Trait] = Field(min_length=3, max_length=3)


class ChargeItem(_Strict):
    name: str
    amount: int
    due_on: str


class NextMonthSlide(_Slide):
    type: Literal["next_month"]
    committed_total: int
    items: list[ChargeItem]
    play_id: str | None


class ShareCategory(_Strict):
    name: str
    pct: float


class ShareSlide(_Slide):
    type: Literal["share"]
    mode_key: ModeKey | None
    headline_pct: float | None
    """Against the month before; `None` on a first month."""
    top3: list[ShareCategory] = Field(max_length=3)
    small_count: int
    top_day: Weekday | None


MonthlySlide = Annotated[
    MonthLineSlide
    | IncomeVsSpendSlide
    | CategoriesSlide
    | SmallPurchasesSlide
    | WeekdaysSlide
    | CapsSlide
    | FixedChargesSlide
    | ModeSlide
    | NextMonthSlide
    | ShareSlide,
    Field(discriminator="type"),
]


# --- Tu semana ------------------------------------------------------------------------


class WeekCoverSlide(_Slide):
    type: Literal["week_cover"]
    total: int
    normal: int | None
    """Mean of the last eight weeks that had spending; `None` without any."""
    delta_pct: float | None


class TopMovement(_Strict):
    label: str
    amount: int
    more: int
    """The other expenses of the top day."""


class WeekDaysSlide(_Slide):
    type: Literal["week_days"]
    by_day: list[int] = Field(min_length=7, max_length=7)
    top_day: Weekday
    top_pct: float
    top_movement: TopMovement
    without_top: int | None


class WeekCategoryItem(_Strict):
    category_id: str | None
    """`None` is the unclassified bucket."""
    name: str
    icon: str | None
    amount: int
    count: int
    pct: float


class WeekCategoriesSlide(_Slide):
    type: Literal["week_categories"]
    items: list[WeekCategoryItem] = Field(min_length=1, max_length=3)
    small_count: int
    small_total: int


class WeekCapItem(_Strict):
    name: str
    scope: CapScope
    target: int
    spent: int
    runs_out_on: str | None
    per_day: int | None
    one_off: bool


class WeekCapsSlide(_Slide):
    type: Literal["week_caps"]
    items: list[WeekCapItem] = Field(min_length=1)


class UpcomingSlide(_Slide):
    type: Literal["upcoming"]
    items: list[ChargeItem]
    free_balance: int
    per_day: int
    until: str


class PreviousPlay(_Strict):
    text: str
    status: str


class WeekPlaySlide(_Slide):
    type: Literal["week_play"]
    previous: PreviousPlay | None
    play_id: str | None


WeeklySlide = Annotated[
    WeekCoverSlide
    | WeekDaysSlide
    | WeekCategoriesSlide
    | WeekCapsSlide
    | UpcomingSlide
    | WeekPlaySlide,
    Field(discriminator="type"),
]


class MonthlyPayload(_Strict):
    version: Literal[2]
    slides: list[MonthlySlide] = Field(min_length=1)


class WeeklyPayload(_Strict):
    version: Literal[2]
    slides: list[WeeklySlide] = Field(min_length=1)


MONTHLY_PAYLOAD_ADAPTER: TypeAdapter[MonthlyPayload] = TypeAdapter(MonthlyPayload)
WEEKLY_PAYLOAD_ADAPTER: TypeAdapter[WeeklyPayload] = TypeAdapter(WeeklyPayload)
