from fastapi import APIRouter, Depends

from application.use_cases.auth import LoginUserUseCase, RegisterUserUseCase
from dtos.request.auth.auth_request import (LoginRequestDTO,
                                            UserCreateRequestDTO)
from dtos.response.auth.auth_response_dto import LoginResponseDTO
from dtos.response.user.user_response import UserBaseResponseDTO
from infrastructure.dependencies import (
    get_current_user_from_request_use_case, get_login_use_case,
    get_register_user_use_case)
from infrastructure.logging import get_logger

logger = get_logger("routes.auth")
auth_router = APIRouter(prefix="/auth", tags=["auth"])


@auth_router.post(
    "/login",
    response_model=LoginResponseDTO,
    summary="Autenticar usuario (obtener JWT)",
)
async def login(
    user_login: LoginRequestDTO,
    login_use_case: LoginUserUseCase = Depends(get_login_use_case),
) -> LoginResponseDTO:
    """Autentica un usuario y devuelve token JWT + datos básicos."""
    logger.info("[POST /auth/login] attempt email=%s", user_login.email)
    response = await login_use_case.execute(user_login)
    logger.info(
        "[POST /auth/login] success user_id=%s email=%s",
        response.user.user_id if response.user else None,
        response.user.email if response.user else None,
    )
    return response


@auth_router.post(
    "/register",
    response_model=LoginResponseDTO,
    summary="Registrar nuevo usuario",
)
async def register(
    user_data: UserCreateRequestDTO,
    register_use_case: RegisterUserUseCase = Depends(get_register_user_use_case),
    login_use_case: LoginUserUseCase = Depends(get_login_use_case),
) -> LoginResponseDTO:
    """Registra un usuario nuevo y retorna su representación básica."""
    logger.info("[POST /auth/register] email=%s", user_data.email)
    created = await register_use_case.execute(user_data)
    logger.info(
        "[POST /auth/register] created user_id=%s", getattr(created, "user_id", None)
    )
    login_request = LoginRequestDTO(email=user_data.email, password=user_data.password)

    return await login_use_case.execute(login_request)


@auth_router.get(
    "/me",
    response_model=UserBaseResponseDTO,
    summary="Información del usuario autenticado",
)
async def get_current_user_info(
    current_user: UserBaseResponseDTO = Depends(get_current_user_from_request_use_case),
) -> UserBaseResponseDTO:
    """Devuelve la información del usuario autenticado actual."""
    logger.debug("[GET /auth/me] user_id=%s", getattr(current_user, "id", None))
    # Use correct attribute name user_id (the DTO exposes user_id, not id)
    logger.debug(
        "[GET /auth/me] user_id=%s (validated)", getattr(current_user, "user_id", None)
    )
    return current_user
