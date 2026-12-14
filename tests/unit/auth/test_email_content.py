from src.modules.auth.adapters.outbound.email.email_content import build_code_email


def test_spanish_verification_email_is_the_default() -> None:
    content = build_code_email("verify_email", "123456", "es", 15)

    assert content.subject == "Tu código de Deshka: 123456"
    assert "confirmar tu correo" in content.text
    assert "15 minutos" in content.text
    assert "ignora este correo" in content.text
    assert "123456" in content.html


def test_english_password_reset_email() -> None:
    content = build_code_email("reset_password", "987654", "en", 10)

    assert content.subject == "Your Deshka code: 987654"
    assert "change your Deshka password" in content.text
    assert "10 minutes" in content.text
    assert "ignore this email" in content.text


def test_unknown_language_falls_back_to_spanish() -> None:
    assert build_code_email("verify_email", "1", "fr", 15).subject.startswith("Tu código")


def test_regional_english_counts_as_english() -> None:
    assert build_code_email("verify_email", "1", "en-US", 15).subject.startswith("Your Deshka")


def test_the_html_names_what_the_code_is_for_and_carries_it_digit_by_digit() -> None:
    html = build_code_email("verify_email", "482917", "es", 15).html

    assert "Confirma tu correo" in html
    assert "Vence en 15 minutos" in html
    assert html.count('class="digit"') == 6
    assert "$" not in html


def test_the_password_email_has_its_own_title_in_english() -> None:
    html = build_code_email("reset_password", "482917", "en", 10).html

    assert "Change your password" in html
    assert "It expires in 10 minutes" in html


def test_pictures_come_from_the_assets_address_when_there_is_one() -> None:
    html = build_code_email(
        "verify_email", "482917", "es", 15, "https://api.example.com/email-assets/"
    ).html

    assert "https://api.example.com/email-assets/character.png" in html
    assert "https://api.example.com/email-assets/hero.jpg" in html
    assert "https://api.example.com/email-assets/icon.png" in html


def test_without_an_address_the_email_goes_out_whole_and_without_pictures() -> None:
    html = build_code_email("verify_email", "482917", "es", 15).html

    assert "<img" not in html
    assert "Deshka" in html
    assert html.count('class="digit"') == 6


def test_every_picture_the_email_points_at_is_in_the_folder_the_api_serves() -> None:
    from src.modules.auth.adapters.outbound.email.email_content import ASSETS_DIR

    assert {path.name for path in ASSETS_DIR.iterdir()} >= {
        "character.png",
        "hero.jpg",
        "icon.png",
    }
