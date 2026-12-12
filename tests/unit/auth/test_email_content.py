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
