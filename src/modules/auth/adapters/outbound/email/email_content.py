from dataclasses import dataclass
from html import escape
from pathlib import Path
from string import Template
from typing import Literal

Purpose = Literal["verify_email", "reset_password"]

_HERE = Path(__file__).parent

# The pictures the email points at. The API serves this folder itself, so the
# email needs no other host — see `EMAIL_ASSETS_ROUTE` in the app.
ASSETS_DIR = _HERE / "assets"
EMAIL_ASSETS_ROUTE = "/email-assets"

_TEMPLATE = Template((_HERE / "code_email.html").read_text(encoding="utf-8"))

# What the hero looks like before its picture arrives, or when a mail client
# refuses pictures: the same violet, without the stars.
_HERO_GRADIENT = "background-image:linear-gradient(180deg,#1A1040 0%,#0B0817 100%)"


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
        "verify_email_title": "Confirma tu correo",
        "reset_password_title": "Cambia tu contraseña",
        "verify_email_lead": "Escribe este código en la app para terminar de crear tu cuenta.",
        "reset_password_lead": "Escribe este código en la app para elegir una contraseña nueva.",
        "code_label": "TU CÓDIGO",
        "expires": "Vence en {minutes} minutos.",
        "ignore": "Si no lo pediste, ignora este correo.",
        "ignore_html": "Si no lo pediste, ignora este correo: sin el código no pasa nada.",
        "why": "Te escribimos porque alguien pidió este código con tu correo.",
    },
    "en": {
        "subject": "Your Deshka code: {code}",
        "verify_email": "Use this code to confirm your email in Deshka.",
        "reset_password": "Use this code to change your Deshka password.",
        "verify_email_title": "Confirm your email",
        "reset_password_title": "Change your password",
        "verify_email_lead": "Type this code in the app to finish creating your account.",
        "reset_password_lead": "Type this code in the app to choose a new password.",
        "code_label": "YOUR CODE",
        "expires": "It expires in {minutes} minutes.",
        "ignore": "If you did not ask for it, ignore this email.",
        "ignore_html": "If you did not ask for it, ignore this email: nothing happens "
        "without the code.",
        "why": "We wrote because someone asked for this code with your email.",
    },
}

_DIGIT = (
    '<td class="digit" align="center" width="44" height="56" bgcolor="#1F1D2B" '
    'style="width:44px;height:56px;background:#1F1D2B;border:1px solid #4A3F6B;'
    "border-radius:14px;font-family:'Geist Mono',ui-monospace,Menlo,Consolas,monospace;"
    'font-size:26px;line-height:56px;font-weight:500;color:#F3F1FA">{digit}</td>'
)
_GAP = '<td class="gap" width="7" style="width:7px;font-size:0;line-height:0">&nbsp;</td>'


def build_code_email(
    purpose: Purpose,
    code: str,
    language: str,
    expires_in_minutes: int,
    assets_url: str = "",
) -> EmailContent:
    """The one-time code email: Spanish unless `language` is English.

    `assets_url` is where the pictures are served from. Without it the email goes
    out with no pictures and still reads whole: the name, the code and the copy
    are all text.
    """
    lang = "en" if language.lower().startswith("en") else "es"
    copy = _COPY[lang]
    intro = copy[purpose]
    expires = copy["expires"].format(minutes=expires_in_minutes)
    subject = copy["subject"].format(code=code)
    base = assets_url.rstrip("/")

    html = _TEMPLATE.substitute(
        lang=lang,
        subject=escape(subject),
        preheader=escape(copy[f"{purpose}_lead"]),
        hero_background=(
            f"background-image:url('{escape(base)}/hero.jpg')" if base else _HERO_GRADIENT
        ),
        character=(
            f'<img class="who" src="{escape(base)}/character.png" alt="" height="136" '
            'style="display:block;height:136px;width:auto;margin:24px auto 0;border:0">'
            if base
            else '<div style="height:70px;line-height:70px;font-size:0">&nbsp;</div>'
        ),
        title=escape(copy[f"{purpose}_title"]),
        lead=escape(copy[f"{purpose}_lead"]),
        code_label=escape(copy["code_label"]),
        digits=_GAP.join(_DIGIT.format(digit=escape(digit)) for digit in code),
        expires=escape(expires.rstrip(".")),
        ignore=escape(copy["ignore_html"]),
        icon=(
            f'<td width="46" valign="middle" style="width:46px;padding-top:18px">'
            f'<img src="{escape(base)}/icon.png" alt="" width="34" height="34" '
            'style="display:block;width:34px;height:34px;border-radius:9px;border:0"></td>'
            if base
            else ""
        ),
        why=escape(copy["why"]),
    )
    return EmailContent(
        subject=subject,
        text=f"{intro}\n\n{code}\n\n{expires} {copy['ignore']}\n",
        html=html,
    )
