from dataclasses import dataclass
from html import escape
from typing import Literal

Purpose = Literal["verify_email", "reset_password"]


@dataclass(frozen=True)
class EmailContent:
    subject: str
    text: str
    html: str


_COPY = {
    "es": {
        "subject": "Tu código de Deshka: {code}",
        "verify_email": "Usa este código para confirmar tu correo en Deshka.",
        "reset_password": "Usa este código para cambiar tu contraseña de Deshka.",
        "expires": "Vence en {minutes} minutos.",
        "ignore": "Si no lo pediste, ignora este correo.",
    },
    "en": {
        "subject": "Your Deshka code: {code}",
        "verify_email": "Use this code to confirm your email in Deshka.",
        "reset_password": "Use this code to change your Deshka password.",
        "expires": "It expires in {minutes} minutes.",
        "ignore": "If you did not ask for it, ignore this email.",
    },
}


def build_code_email(
    purpose: Purpose, code: str, language: str, expires_in_minutes: int
) -> EmailContent:
    """Short bilingual email carrying a one-time code; Spanish unless `language` is English."""
    copy = _COPY["en" if language.lower().startswith("en") else "es"]
    intro = copy[purpose]
    expires = copy["expires"].format(minutes=expires_in_minutes)
    ignore = copy["ignore"]
    return EmailContent(
        subject=copy["subject"].format(code=code),
        text=f"{intro}\n\n{code}\n\n{expires} {ignore}\n",
        html=(
            f"<p>{escape(intro)}</p>"
            f'<p><span style="font-family:monospace;font-size:32px;letter-spacing:6px">'
            f"{escape(code)}</span></p>"
            f"<p>{escape(expires)} {escape(ignore)}</p>"
        ),
    )
