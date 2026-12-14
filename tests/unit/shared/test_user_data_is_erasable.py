import pytest

from src.core.documents import ALL_DOCUMENTS
from src.modules.auth.adapters.outbound.persistence.documents.user_document import UserDocument

_OWNED = [doc for doc in ALL_DOCUMENTS if doc is not UserDocument]


@pytest.mark.parametrize("document", _OWNED, ids=lambda doc: doc.__name__)
def test_every_collection_declares_a_user_id(document: type) -> None:
    """Account deletion sweeps each collection by `user_id`. A new collection without
    that field would silently survive deletion, so it fails here instead."""
    assert "user_id" in document.model_fields  # type: ignore[attr-defined]
