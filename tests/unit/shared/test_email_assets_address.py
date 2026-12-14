from src.shared.adapters.outbound.config.settings import Settings


def _settings(**values: str) -> Settings:
    return Settings(_env_file=None, **values)  # type: ignore[arg-type,call-arg]


def test_the_address_set_by_hand_wins() -> None:
    settings = _settings(
        email_assets_url="https://cdn.example.com/mail", railway_public_domain="api.example.com"
    )

    assert settings.email_assets_base_url == "https://cdn.example.com/mail"


def test_otherwise_it_is_this_api_on_its_public_address() -> None:
    settings = _settings(railway_public_domain="api.example.com")

    assert settings.email_assets_base_url == "https://api.example.com/email-assets"


def test_with_neither_there_is_no_address() -> None:
    assert _settings().email_assets_base_url == ""
