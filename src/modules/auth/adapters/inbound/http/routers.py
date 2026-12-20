from uuid import UUID

from fastapi import APIRouter, Depends, status

from src.modules.auth.adapters.inbound.http.schemas import (
    AuthResponse,
    CurrentUserResponse,
    DeleteAccountRequest,
    ForgotPasswordRequest,
    LoginRequest,
    LogoutRequest,
    PendingVerificationResponse,
    RefreshRequest,
    RegisterRequest,
    ResendCodeRequest,
    ResetPasswordRequest,
    UpdateMeRequest,
    UpdatePreferencesRequest,
    VerifyEmailRequest,
)
from src.modules.auth.application.dto.delete_account import DeleteAccountInputDTO
from src.modules.auth.application.dto.forgot_password import ForgotPasswordInputDTO
from src.modules.auth.application.dto.login import LoginInputDTO
from src.modules.auth.application.dto.register import RegisterInputDTO
from src.modules.auth.application.dto.resend_code import ResendCodeInputDTO
from src.modules.auth.application.dto.reset_password import ResetPasswordInputDTO
from src.modules.auth.application.dto.token import LogoutInputDTO, RefreshInputDTO
from src.modules.auth.application.dto.update_display_name import UpdateDisplayNameInputDTO
from src.modules.auth.application.dto.update_preferences import UpdatePreferencesInputDTO
from src.modules.auth.application.dto.user_profile import UserProfileDTO
from src.modules.auth.application.dto.verify_email import VerifyEmailInputDTO
from src.modules.auth.application.ports.auth_repository import AuthRepository
from src.modules.auth.application.use_cases.delete_user_account import DeleteUserAccountUseCase
from src.modules.auth.application.use_cases.forgot_password import ForgotPasswordUseCase
from src.modules.auth.application.use_cases.login import LoginUseCase
from src.modules.auth.application.use_cases.logout import LogoutUseCase
from src.modules.auth.application.use_cases.refresh import RefreshUseCase
from src.modules.auth.application.use_cases.register import RegisterUseCase
from src.modules.auth.application.use_cases.resend_code import ResendCodeUseCase
from src.modules.auth.application.use_cases.reset_password import ResetPasswordUseCase
from src.modules.auth.application.use_cases.update_display_name import (
    UpdateDisplayNameUseCase,
)
from src.modules.auth.application.use_cases.update_preferences import (
    UpdatePreferencesUseCase,
)
from src.modules.auth.application.use_cases.verify_email import VerifyEmailUseCase
from src.modules.auth.domain.errors import InvalidCredentialsError
from src.shared.adapters.inbound.http.dependencies import get_current_user_id

router = APIRouter(prefix="/auth", tags=["auth"])


def _depends_register_use_case() -> RegisterUseCase:
    from src.core.di.container import get_container

    return get_container().register_use_case


def _depends_login_use_case() -> LoginUseCase:
    from src.core.di.container import get_container

    return get_container().login_use_case


def _depends_verify_email_use_case() -> VerifyEmailUseCase:
    from src.core.di.container import get_container

    return get_container().verify_email_use_case


def _depends_resend_code_use_case() -> ResendCodeUseCase:
    from src.core.di.container import get_container

    return get_container().resend_code_use_case


def _depends_forgot_password_use_case() -> ForgotPasswordUseCase:
    from src.core.di.container import get_container

    return get_container().forgot_password_use_case


def _depends_reset_password_use_case() -> ResetPasswordUseCase:
    from src.core.di.container import get_container

    return get_container().reset_password_use_case


def _depends_refresh_use_case() -> RefreshUseCase:
    from src.core.di.container import get_container

    return get_container().refresh_use_case


def _depends_logout_use_case() -> LogoutUseCase:
    from src.core.di.container import get_container

    return get_container().logout_use_case


def _depends_delete_user_account_use_case() -> DeleteUserAccountUseCase:
    from src.core.di.container import get_container

    return get_container().delete_user_account_use_case


def _depends_auth_repository() -> AuthRepository:
    from src.core.di.container import get_container

    return get_container().auth_repository


def _depends_update_display_name_use_case() -> UpdateDisplayNameUseCase:
    from src.core.di.container import get_container

    return get_container().update_display_name_use_case


def _depends_update_preferences_use_case() -> UpdatePreferencesUseCase:
    from src.core.di.container import get_container

    return get_container().update_preferences_use_case


@router.post(
    "/register",
    status_code=status.HTTP_201_CREATED,
    response_model=PendingVerificationResponse,
)
async def register(
    body: RegisterRequest,
    use_case: RegisterUseCase = Depends(_depends_register_use_case),
) -> PendingVerificationResponse:
    output = await use_case.execute(
        RegisterInputDTO(
            email=body.email,
            password=body.password,
            display_name=body.display_name,
            language=body.language,
            currency=body.currency,
        )
    )
    return PendingVerificationResponse(**output.model_dump())


@router.post("/verify-email", response_model=AuthResponse)
async def verify_email(
    body: VerifyEmailRequest,
    use_case: VerifyEmailUseCase = Depends(_depends_verify_email_use_case),
) -> AuthResponse:
    output = await use_case.execute(VerifyEmailInputDTO(email=body.email, code=body.code))
    return AuthResponse(**output.model_dump())


@router.post("/resend-code", status_code=status.HTTP_202_ACCEPTED)
async def resend_code(
    body: ResendCodeRequest,
    use_case: ResendCodeUseCase = Depends(_depends_resend_code_use_case),
) -> dict[str, str]:
    await use_case.execute(ResendCodeInputDTO(email=body.email))
    return {"status": "sent"}


@router.post("/forgot-password", status_code=status.HTTP_202_ACCEPTED)
async def forgot_password(
    body: ForgotPasswordRequest,
    use_case: ForgotPasswordUseCase = Depends(_depends_forgot_password_use_case),
) -> dict[str, str]:
    await use_case.execute(ForgotPasswordInputDTO(email=body.email))
    return {"status": "sent"}


@router.post("/reset-password", response_model=AuthResponse)
async def reset_password(
    body: ResetPasswordRequest,
    use_case: ResetPasswordUseCase = Depends(_depends_reset_password_use_case),
) -> AuthResponse:
    output = await use_case.execute(
        ResetPasswordInputDTO(email=body.email, code=body.code, new_password=body.new_password)
    )
    return AuthResponse(**output.model_dump())


@router.post("/login", response_model=AuthResponse)
async def login(
    body: LoginRequest,
    use_case: LoginUseCase = Depends(_depends_login_use_case),
) -> AuthResponse:
    output = await use_case.execute(LoginInputDTO(email=body.email, password=body.password))
    return AuthResponse(**output.model_dump())


@router.post("/refresh", response_model=AuthResponse)
async def refresh(
    body: RefreshRequest,
    use_case: RefreshUseCase = Depends(_depends_refresh_use_case),
) -> AuthResponse:
    output = await use_case.execute(RefreshInputDTO(refresh_token=body.refresh_token))
    return AuthResponse(**output.model_dump())


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    body: LogoutRequest,
    use_case: LogoutUseCase = Depends(_depends_logout_use_case),
) -> None:
    await use_case.execute(LogoutInputDTO(refresh_token=body.refresh_token))


@router.post("/delete-account", status_code=status.HTTP_204_NO_CONTENT)
async def delete_account(
    body: DeleteAccountRequest,
    user_id: UUID = Depends(get_current_user_id),
    use_case: DeleteUserAccountUseCase = Depends(_depends_delete_user_account_use_case),
) -> None:
    await use_case.execute(DeleteAccountInputDTO(user_id=user_id, password=body.password))


@router.get("/me", response_model=CurrentUserResponse)
async def me(
    user_id: UUID = Depends(get_current_user_id),
    repository: AuthRepository = Depends(_depends_auth_repository),
) -> CurrentUserResponse:
    user = await repository.find_by_id(user_id)
    if user is None:
        raise InvalidCredentialsError()
    return CurrentUserResponse(**UserProfileDTO.from_domain(user).model_dump())


@router.patch("/me", response_model=CurrentUserResponse)
async def update_me(
    body: UpdateMeRequest,
    user_id: UUID = Depends(get_current_user_id),
    use_case: UpdateDisplayNameUseCase = Depends(_depends_update_display_name_use_case),
) -> CurrentUserResponse:
    output = await use_case.execute(
        UpdateDisplayNameInputDTO(user_id=user_id, display_name=body.display_name)
    )
    return CurrentUserResponse(**output.model_dump())


@router.patch("/me/preferences", response_model=CurrentUserResponse)
async def update_my_preferences(
    body: UpdatePreferencesRequest,
    user_id: UUID = Depends(get_current_user_id),
    use_case: UpdatePreferencesUseCase = Depends(_depends_update_preferences_use_case),
) -> CurrentUserResponse:
    output = await use_case.execute(
        UpdatePreferencesInputDTO(
            user_id=user_id,
            language=body.language,
            currency=body.currency,
            theme=body.theme,
            objective=body.objective,
            timezone=body.timezone,
        )
    )
    return CurrentUserResponse(**output.model_dump())
