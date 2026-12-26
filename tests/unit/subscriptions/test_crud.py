from uuid import uuid4

import pytest

from src.modules.subscriptions.adapters.outbound.persistence.documents.subscription_document import (  # noqa: E501
    SubscriptionDocument,
)
from src.modules.subscriptions.application.dto.subscription_commands import (
    CreateSubscriptionInputDTO,
    DeleteSubscriptionInputDTO,
    ListSubscriptionsInputDTO,
    UpdateSubscriptionInputDTO,
)
from src.modules.subscriptions.application.services.subscription_references import (
    SubscriptionReferences,
)
from src.modules.subscriptions.application.use_cases.create_subscription import (
    CreateSubscriptionUseCase,
)
from src.modules.subscriptions.application.use_cases.delete_subscription import (
    DeleteSubscriptionUseCase,
)
from src.modules.subscriptions.application.use_cases.list_subscriptions import (
    ListSubscriptionsUseCase,
)
from src.modules.subscriptions.application.use_cases.update_subscription import (
    UpdateSubscriptionUseCase,
)
from src.modules.subscriptions.domain.errors import (
    InvalidSubscriptionError,
    SubscriptionCategoryNotFoundError,
    SubscriptionNotFoundError,
    SubscriptionSourceCurrencyMismatchError,
    SubscriptionSourceNotFoundError,
)

from .fakes import (
    ACCOUNT,
    CARD,
    CURRENCY,
    TODAY,
    FakeCategoryReader,
    FakeRemindDefaultReader,
    FakeSourceReader,
    FakeSubscriptionRepository,
    FixedClock,
    subscription,
)


def build(repository: FakeSubscriptionRepository | None = None, **overrides: object):
    repo = repository or FakeSubscriptionRepository()
    references = SubscriptionReferences(
        source_reader=overrides.get("source_reader") or FakeSourceReader(),  # type: ignore[arg-type]
        category_reader=overrides.get("category_reader") or FakeCategoryReader(),  # type: ignore[arg-type]
    )
    return (
        repo,
        CreateSubscriptionUseCase(
            subscription_repository=repo,
            references=references,
            remind_default_reader=overrides.get("remind_default_reader")  # type: ignore[arg-type]
            or FakeRemindDefaultReader(),
            clock=FixedClock(),
        ),
        UpdateSubscriptionUseCase(subscription_repository=repo, references=references),
        DeleteSubscriptionUseCase(subscription_repository=repo),
        ListSubscriptionsUseCase(subscription_repository=repo),
    )


def create_input(**overrides: object) -> CreateSubscriptionInputDTO:
    payload = {
        "user_id": uuid4(),
        "currency": CURRENCY,
        "today": TODAY,
        "name": "Netflix",
        "amount": 30_900,
        "frequency": "monthly",
        "first_charge_on": "2026-07-28",
        "source_type": "account",
        "source_id": ACCOUNT.id,
        "category_id": "subs",
    }
    payload.update(overrides)
    return CreateSubscriptionInputDTO(**payload)  # type: ignore[arg-type]


@pytest.mark.asyncio
async def test_creating_a_subscription_stores_it_active_with_its_next_charge() -> None:
    repo, create, _, _, _ = build()

    output = await create.execute(create_input())

    assert output.active is True
    assert output.next_charge_on == "2026-07-28"
    assert output.currency == CURRENCY
    assert len(repo.subscriptions) == 1


@pytest.mark.asyncio
async def test_a_charge_can_be_taken_from_a_credit_card() -> None:
    """Most subscriptions are: the model must not assume a debit account."""
    _, create, _, _, _ = build()

    output = await create.execute(create_input(source_type="credit_card", source_id=CARD.id))

    assert (output.source_type, output.source_id) == ("credit_card", CARD.id)


@pytest.mark.asyncio
async def test_icon_and_color_fall_back_to_the_subscriptions_defaults() -> None:
    _, create, _, _, _ = build()

    output = await create.execute(create_input(icon=None, color=None))

    assert (output.icon, output.color) == ("refresh", "amber")


@pytest.mark.asyncio
async def test_an_unknown_source_is_refused() -> None:
    _, create, _, _, _ = build()

    with pytest.raises(SubscriptionSourceNotFoundError):
        await create.execute(create_input(source_id="ghost"))


@pytest.mark.asyncio
async def test_an_unknown_category_is_refused() -> None:
    _, create, _, _, _ = build()

    with pytest.raises(SubscriptionCategoryNotFoundError):
        await create.execute(create_input(category_id="ghost"))


@pytest.mark.asyncio
async def test_a_source_in_another_currency_is_refused() -> None:
    """Its own error: the account and the home currency disagree, and no field in the
    form fixes that — the message has to say what is actually wrong."""
    _, create, _, _, _ = build(source_reader=FakeSourceReader(currency="USD"))

    with pytest.raises(SubscriptionSourceCurrencyMismatchError):
        await create.execute(create_input())


@pytest.mark.asyncio
async def test_an_unknown_frequency_is_refused() -> None:
    _, create, _, _, _ = build()

    with pytest.raises(InvalidSubscriptionError):
        await create.execute(create_input(frequency="fortnightly"))


@pytest.mark.asyncio
async def test_pausing_is_an_edit_that_stops_the_next_charge() -> None:
    sub = subscription()
    repo, _, update, _, _ = build(FakeSubscriptionRepository([sub]))

    output = await update.execute(
        UpdateSubscriptionInputDTO(
            user_id=sub.user_id,
            currency=CURRENCY,
            today=TODAY,
            subscription_id=sub.id,
            active=False,
        )
    )

    assert output.active is False
    assert output.next_charge_on is None
    assert repo.subscriptions[0].active is False


@pytest.mark.asyncio
async def test_an_absent_field_keeps_its_stored_value() -> None:
    sub = subscription(name="Netflix", amount=30_900)
    _, _, update, _, _ = build(FakeSubscriptionRepository([sub]))

    output = await update.execute(
        UpdateSubscriptionInputDTO(
            user_id=sub.user_id,
            currency=CURRENCY,
            today=TODAY,
            subscription_id=sub.id,
            amount=44_900,
        )
    )

    assert (output.name, output.amount) == ("Netflix", 44_900)
    assert output.first_charge_on == sub.first_charge_on


@pytest.mark.asyncio
async def test_editing_someone_elses_subscription_is_a_not_found() -> None:
    sub = subscription()
    _, _, update, _, _ = build(FakeSubscriptionRepository([sub]))

    with pytest.raises(SubscriptionNotFoundError):
        await update.execute(
            UpdateSubscriptionInputDTO(
                user_id=uuid4(),
                currency=CURRENCY,
                today=TODAY,
                subscription_id=sub.id,
                amount=1,
            )
        )


@pytest.mark.asyncio
async def test_deleting_a_missing_subscription_is_a_not_found() -> None:
    _, _, _, delete, _ = build()

    with pytest.raises(SubscriptionNotFoundError):
        await delete.execute(DeleteSubscriptionInputDTO(user_id=uuid4(), subscription_id="ghost"))


@pytest.mark.asyncio
async def test_the_totals_count_what_is_running_and_list_what_exists() -> None:
    """A paused subscription is still shown — you just are not paying for it."""
    user_id = uuid4()
    repo = FakeSubscriptionRepository(
        [
            subscription(user_id=user_id, amount=30_900, frequency="monthly"),
            subscription(user_id=user_id, amount=120_000, frequency="yearly"),
            subscription(user_id=user_id, amount=99_000, frequency="monthly", active=False),
        ]
    )
    _, _, _, _, list_subs = build(repo)

    output = await list_subs.execute(
        ListSubscriptionsInputDTO(user_id=user_id, currency=CURRENCY, today=TODAY)
    )

    assert len(output.subscriptions) == 3
    assert output.count == 2
    assert output.monthly == 30_900 + 10_000
    assert output.yearly == 370_800 + 120_000


@pytest.mark.asyncio
async def test_the_list_is_tenant_scoped() -> None:
    mine, theirs = uuid4(), uuid4()
    repo = FakeSubscriptionRepository([subscription(user_id=mine), subscription(user_id=theirs)])
    _, _, _, _, list_subs = build(repo)

    output = await list_subs.execute(
        ListSubscriptionsInputDTO(user_id=mine, currency=CURRENCY, today=TODAY)
    )

    assert len(output.subscriptions) == 1


@pytest.mark.asyncio
async def test_a_new_subscription_takes_the_notice_the_person_usually_wants() -> None:
    repo, create, _, _, _ = build(remind_default_reader=FakeRemindDefaultReader("three_days"))

    output = await create.execute(create_input())

    assert output.remind == "three_days"
    assert repo.subscriptions[0].remind == "three_days"


@pytest.mark.asyncio
async def test_a_notice_said_in_the_form_wins_over_the_usual_one() -> None:
    _, create, _, _, _ = build(remind_default_reader=FakeRemindDefaultReader("three_days"))

    output = await create.execute(create_input(remind="none"))

    assert output.remind == "none"


@pytest.mark.asyncio
@pytest.mark.parametrize("bad", ["two_days", "", "DAY_BEFORE"])
async def test_an_unknown_notice_is_refused_on_create_and_on_update(bad: str) -> None:
    owner = uuid4()
    existing = subscription(user_id=owner)
    repo, create, update, _, _ = build(FakeSubscriptionRepository([existing]))

    with pytest.raises(InvalidSubscriptionError):
        await create.execute(create_input(remind=bad))
    with pytest.raises(InvalidSubscriptionError):
        await update.execute(
            UpdateSubscriptionInputDTO(
                user_id=owner,
                currency=CURRENCY,
                today=TODAY,
                subscription_id=existing.id,
                remind=bad,
            )
        )
    assert [s.remind for s in repo.subscriptions] == ["day_before"]


@pytest.mark.asyncio
async def test_the_notice_is_patched_alone_and_left_alone_by_other_edits() -> None:
    owner = uuid4()
    existing = subscription(user_id=owner, remind="week_before")
    _, _, update, _, _ = build(FakeSubscriptionRepository([existing]))

    def patch(**changes: object) -> UpdateSubscriptionInputDTO:
        return UpdateSubscriptionInputDTO(
            user_id=owner,
            currency=CURRENCY,
            today=TODAY,
            subscription_id=existing.id,
            **changes,  # type: ignore[arg-type]
        )

    renamed = await update.execute(patch(name="Netflix 4K"))
    assert renamed.remind == "week_before"

    changed = await update.execute(patch(remind="same_day"))
    assert (changed.name, changed.remind) == ("Netflix 4K", "same_day")


def test_a_subscription_stored_before_reminders_existed_reads_as_the_day_before() -> None:
    """The entity and the document both default it, so neither an old document nor
    code that builds a subscription without saying is left without a notice."""
    assert subscription().with_changes().remind == "day_before"
    assert SubscriptionDocument.model_fields["remind"].default == "day_before"


# ── no amount: a bill that only reminds ──────────────────────────────────────


@pytest.mark.asyncio
async def test_a_subscription_can_be_created_without_an_amount() -> None:
    """ "Recuérdame pagar el internet los 10": the number is not known until the bill
    arrives, and asking for one would only produce a made-up figure."""
    repo, create, _, _, _ = build()

    output = await create.execute(create_input(name="Internet", amount=None))

    assert output.amount is None
    assert output.next_charge_on == "2026-07-28"
    assert repo.subscriptions[0].amount is None


@pytest.mark.asyncio
async def test_an_amount_can_be_set_later_and_cleared_again() -> None:
    user_id = uuid4()
    repo, create, update, _, _ = build()
    created = await create.execute(create_input(user_id=user_id, amount=None))

    def patch(**changes: object) -> UpdateSubscriptionInputDTO:
        return UpdateSubscriptionInputDTO(
            user_id=user_id,
            currency=CURRENCY,
            today=TODAY,
            subscription_id=created.id,
            **changes,  # type: ignore[arg-type]
        )

    assert (await update.execute(patch(amount=95_000))).amount == 95_000
    # Saying nothing about the amount leaves it alone…
    assert (await update.execute(patch(name="Internet hogar"))).amount == 95_000
    # …and clearing it is its own, explicit, answer.
    assert (await update.execute(patch(clear_amount=True))).amount is None
    assert repo.subscriptions[0].amount is None


@pytest.mark.asyncio
async def test_the_totals_skip_what_has_no_amount() -> None:
    user_id = uuid4()
    repo = FakeSubscriptionRepository(
        [
            subscription(user_id=user_id, amount=30_900, frequency="monthly"),
            subscription(user_id=user_id, name="Internet", amount=None, frequency="monthly"),
            subscription(user_id=user_id, name="Predial", amount=None, frequency="yearly"),
        ]
    )
    _, _, _, _, list_subs = build(repo)

    output = await list_subs.execute(
        ListSubscriptionsInputDTO(user_id=user_id, currency=CURRENCY, today=TODAY)
    )

    assert len(output.subscriptions) == 3
    assert output.count == 3
    assert (output.monthly, output.yearly) == (30_900, 370_800)


def test_a_subscription_stored_before_amounts_were_optional_still_reads() -> None:
    assert SubscriptionDocument.model_fields["amount"].default is None
