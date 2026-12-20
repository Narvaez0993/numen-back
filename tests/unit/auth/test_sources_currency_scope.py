"""What a currency change writes on each stored document.

The rule: the number the person typed stays the same, so the stored minor units move
by the difference in exponents (COP 0, USD 2). The Mongo round trip is covered in
`tests/integration/test_currency_scope_mongo.py`; this is the arithmetic and the list
of what is covered.
"""

from typing import Any

import pytest

from src.core.documents import ALL_DOCUMENTS
from src.modules.accounts.adapters.outbound.persistence.documents.account_document import (
    AccountDocument,
)
from src.modules.assistant.adapters.outbound.persistence.documents.debt_draft_document import (
    DebtDraftDocument,
)
from src.modules.assistant.adapters.outbound.persistence.documents.movement_draft_document import (
    MovementDraftDocument,
)
from src.modules.auth.adapters.outbound.currency.sources_currency_scope import (
    STAMPED_COLLECTIONS,
    StampedCollection,
    restamped_fields,
)
from src.modules.movements.adapters.outbound.persistence.documents.movement_document import (
    MovementDocument,
)

BY_NAME = {stamped.document.__name__: stamped for stamped in STAMPED_COLLECTIONS}


def stamped(name: str) -> StampedCollection:
    return BY_NAME[name]


def test_a_balance_typed_under_usd_reads_the_same_under_cop() -> None:
    # 1,000,000.00 typed while the currency was USD.
    raw = {"currency": "USD", "balance": 100_000_000, "initial_balance": 100_000_000}

    changes = restamped_fields(raw, stamped("AccountDocument"), "USD", "COP")

    assert changes == {"currency": "COP", "balance": 1_000_000, "initial_balance": 1_000_000}


def test_a_balance_typed_under_cop_reads_the_same_under_usd() -> None:
    raw = {"currency": "COP", "balance": 50_000, "initial_balance": 50_000}

    changes = restamped_fields(raw, stamped("AccountDocument"), "COP", "USD")

    assert changes == {"currency": "USD", "balance": 5_000_000, "initial_balance": 5_000_000}


def test_the_same_exponent_only_relabels() -> None:
    raw = {"currency": "USD", "balance": 1250, "initial_balance": 1250}

    assert restamped_fields(raw, stamped("AccountDocument"), "USD", "EUR") == {"currency": "EUR"}


def test_every_money_field_of_a_card_moves() -> None:
    raw = {"currency": "USD", "debt": 12_345, "initial_debt": 12_345, "limit": 500_000}

    changes = restamped_fields(raw, stamped("CreditCardDocument"), "USD", "COP")

    # 123.45 rounds half up to 123; the limit of 5,000.00 stays 5,000.
    assert changes == {"currency": "COP", "debt": 123, "initial_debt": 123, "limit": 5_000}


@pytest.mark.parametrize(
    ("name", "field"),
    [
        ("SubscriptionDocument", "amount"),
        ("SubscriptionChargeDocument", "amount"),
        ("DebtDocument", "amount"),
        ("GoalDocument", "target"),
    ],
)
def test_labelled_forecasts_keep_their_number(name: str, field: str) -> None:
    raw = {"currency": "COP", field: 39_900}

    assert restamped_fields(raw, stamped(name), "COP", "USD") == {
        "currency": "USD",
        field: 3_990_000,
    }


@pytest.mark.parametrize(
    ("name", "field"),
    [
        ("PocketDocument", "allocated"),
        ("BudgetDocument", "target"),
        ("SharedEventDocument", "total"),
    ],
)
def test_documents_without_a_currency_follow_the_home_currency(name: str, field: str) -> None:
    """They never carried a label, so before this they kept their minor units and
    read 100x off after the change."""
    changes = restamped_fields({field: 20_000_000}, stamped(name), "USD", "COP")

    assert changes == {field: 200_000}  # and no `currency` field is invented


def test_a_loan_moves_every_figure_and_its_prepayments() -> None:
    raw: dict[str, Any] = {
        "balance": 80_000_000.0,
        "payment": 1_234_567.5,
        "insurance": 0,
        "extra_monthly": 200_000.0,
        "rate_ea": 0.112,
        "pay_day": 5,
        "prepayments": [
            {"id": "p1", "on": "2026-01-10", "amount": 5_000_000.0, "mode": "term"},
            {"id": "p2", "on": "2026-02-10", "amount": 250.5, "mode": "payment"},
        ],
    }

    changes = restamped_fields(raw, stamped("LoanDocument"), "COP", "USD")

    assert changes == {
        "balance": 8_000_000_000.0,
        "payment": 123_456_750.0,
        "extra_monthly": 20_000_000.0,
        "prepayments": [
            {"id": "p1", "on": "2026-01-10", "amount": 500_000_000.0, "mode": "term"},
            {"id": "p2", "on": "2026-02-10", "amount": 25_050.0, "mode": "payment"},
        ],
    }


def test_a_loan_is_not_rounded_when_decimals_are_dropped() -> None:
    """Its figures are fractional on purpose: rounding the payment moves the end."""
    raw = {"balance": 1_000_050.0, "payment": 12_345.0, "insurance": 0, "extra_monthly": 0}

    changes = restamped_fields(raw, stamped("LoanDocument"), "USD", "COP")

    assert changes == {"balance": 10_000.5, "payment": 123.45}


def test_a_document_already_in_the_new_currency_is_left_alone() -> None:
    """Scaled by its own label, not by the user's previous currency: a source an
    older re-label left out of step is not moved a second time."""
    raw = {"currency": "COP", "balance": 50_000, "initial_balance": 50_000}

    assert restamped_fields(raw, stamped("AccountDocument"), "USD", "COP") == {}


def test_nothing_changes_between_currencies_of_the_same_exponent_without_a_label() -> None:
    assert restamped_fields({"target": 1250}, stamped("BudgetDocument"), "USD", "EUR") == {}


def test_the_listed_fields_exist_on_their_documents() -> None:
    for entry in STAMPED_COLLECTIONS:
        fields = entry.document.model_fields
        names = (
            entry.amounts
            + entry.fractional_amounts
            + tuple(name for name, _ in entry.embedded_fractional_amounts)
        )
        assert names, entry.document.__name__
        for name in names:
            assert name in fields, f"{entry.document.__name__}.{name}"
        assert ("currency" in fields) is entry.labelled, entry.document.__name__


def test_every_collection_that_carries_a_currency_is_accounted_for() -> None:
    """A new collection with a `currency` field must be restamped or exempted here on
    purpose — otherwise a currency change leaves it behind."""
    # History (it blocks the change) and the assistant's short-lived drafts.
    exempt = {MovementDocument, MovementDraftDocument, DebtDraftDocument}
    covered = {entry.document for entry in STAMPED_COLLECTIONS}
    assert AccountDocument in covered
    for document in ALL_DOCUMENTS:
        if "currency" in document.model_fields:
            assert document in covered | exempt, document.__name__
