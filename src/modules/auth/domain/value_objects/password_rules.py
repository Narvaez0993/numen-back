from src.modules.auth.domain.errors import WeakPasswordError

MIN_PASSWORD_LENGTH = 8


def ensure_strong_password(password: str) -> None:
    """The single password rule, shared by sign-up and password reset."""
    if len(password) < MIN_PASSWORD_LENGTH:
        raise WeakPasswordError()
