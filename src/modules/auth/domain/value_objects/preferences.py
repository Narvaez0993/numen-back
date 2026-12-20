from dataclasses import dataclass
from typing import ClassVar, Literal, cast, get_args

from src.shared.domain.errors import ValidationError
from src.shared.domain.money import DEFAULT_CURRENCY, is_supported_currency
from src.shared.domain.timezones import DEFAULT_TIMEZONE, is_valid_timezone

Language = Literal["es", "en"]
Theme = Literal["light", "dark", "system"]
Objective = Literal["gastos", "ahorrar", "deudas"]

ALLOWED_LANGUAGES: tuple[str, ...] = get_args(Language)
ALLOWED_THEMES: tuple[str, ...] = get_args(Theme)
ALLOWED_OBJECTIVES: tuple[str, ...] = get_args(Objective)


class InvalidPreferencesError(ValidationError):
    code: ClassVar[str] = "auth.invalid_preferences"


@dataclass(frozen=True)
class UserPreferences:
    """User-scoped settings. `currency` is the user's home currency and every amount
    stored for them is in its minor unit.

    `objective` is what the user said they came for, asked once in the onboarding:
    it decides **which figure Home leads with** (their debt, their saving, or their
    spending pace) and it is what the agent anchors its advice to. It lives here
    rather than on the device because a preference that vanishes on reinstall cannot
    anchor anything. `None` means they skipped the question.

    `timezone` is the IANA zone the user's app last reported. `None` means it never
    did (an account older than the field, or an old client): everything that needs
    a zone then reads `effective_timezone`, and the payment reminder keeps trusting
    the phone's UTC offset as it always has.
    """

    language: Language
    currency: str
    theme: Theme
    objective: Objective | None = None
    timezone: str | None = None

    @property
    def effective_timezone(self) -> str:
        return self.timezone or DEFAULT_TIMEZONE

    @classmethod
    def default(cls, *, language: str = "es", currency: str | None = None) -> "UserPreferences":
        """Starting settings. `currency` comes from the device's region when the
        client knows it: a Colombian who never opens the picker used to be handed USD
        in silence and typed "1.000.000" meaning pesos.

        An unsupported code falls back instead of failing — a wrong currency is worth
        correcting, not worth blocking a registration over.
        """
        chosen = (currency or "").strip().upper()
        return cls(
            language=cast(Language, language) if language in ALLOWED_LANGUAGES else "es",
            currency=chosen if is_supported_currency(chosen) else DEFAULT_CURRENCY,
            theme="system",
            objective=None,
        )

    @classmethod
    def create(
        cls,
        language: str,
        currency: str,
        theme: str,
        objective: str | None = None,
        timezone: str | None = None,
    ) -> "UserPreferences":
        if language not in ALLOWED_LANGUAGES:
            raise InvalidPreferencesError(f"Unsupported language: {language}")
        if theme not in ALLOWED_THEMES:
            raise InvalidPreferencesError(f"Unsupported theme: {theme}")
        normalized_currency = currency.strip().upper()
        if not is_supported_currency(normalized_currency):
            raise InvalidPreferencesError(f"Unsupported currency: {currency}")
        if objective is not None and objective not in ALLOWED_OBJECTIVES:
            raise InvalidPreferencesError(f"Unsupported objective: {objective}")
        if timezone is not None and not is_valid_timezone(timezone):
            raise InvalidPreferencesError(f"Unknown time zone: {timezone}")
        return cls(
            language=cast(Language, language),
            currency=normalized_currency,
            theme=cast(Theme, theme),
            objective=cast(Objective, objective) if objective is not None else None,
            timezone=timezone,
        )

    def patched(
        self,
        *,
        language: str | None = None,
        currency: str | None = None,
        theme: str | None = None,
        objective: str | None = None,
        timezone: str | None = None,
    ) -> "UserPreferences":
        """Partial update: absent fields keep their current value."""
        return UserPreferences.create(
            language=language if language is not None else self.language,
            currency=currency if currency is not None else self.currency,
            theme=theme if theme is not None else self.theme,
            objective=objective if objective is not None else self.objective,
            timezone=timezone if timezone is not None else self.timezone,
        )
