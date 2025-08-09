from http.client import HTTPException
from fastapi import APIRouter, Depends, Request

from api.http.common import (
    PaginationParams,
    SortParams,
    get_pagination_params,
    get_sort_params,
)
from api.http.common.response_utils import handle_paginated_request
from application.use_cases.user import GetAllUsersUseCase, GetUserByIdUseCase
from dtos import PaginatedResponseDTO
from dtos.response.user.user_response import UserBaseResponseDTO
from infrastructure.dependencies.use_cases import (
    get_all_users_use_case,
    get_user_by_id_use_case,
)
from infrastructure.logging import get_logger
from ..common.filters.specific_filters import (
    UserFilterParams,
    get_user_filter_params,
)
from infrastructure.dependencies.repositories.database_repos import get_user_repository
from infrastructure.dependencies.services.auth_services import get_password_hasher
from domain.repositories import IUserRepository
from domain.interfaces import IPasswordHasher
from application.mappers.user import UserBidirectionalMapper
from dtos.request.user.update_user_request_dto import UpdateUserRequestDTO

logger = get_logger("routes.user")
user_router = APIRouter(prefix="/users", tags=["Users"])


@user_router.get(
    "/",
    response_model=PaginatedResponseDTO[UserBaseResponseDTO],
    summary="Listar usuarios paginados",
)
async def get_all_users(
    request: Request,
    pagination: PaginationParams = Depends(get_pagination_params),
    sort_params: SortParams = Depends(get_sort_params),
    filters: UserFilterParams = Depends(get_user_filter_params),
    use_case: GetAllUsersUseCase = Depends(get_all_users_use_case),
) -> PaginatedResponseDTO[UserBaseResponseDTO]:
    """Devuelve usuarios con soporte de paginación, filtros y ordenamiento."""
    logger.info(
        "[GET /users] page=%s limit=%s filters=%s sort=%s",
        pagination.page,
        pagination.limit,
        filters,
        sort_params,
    )
    result = await handle_paginated_request(
        endpoint_name="GET /users",
        request=request,
        pagination=pagination,
        sort_params=sort_params,
        filters=filters,
        use_case_execute=use_case.execute,
        logger=logger,
    )
    _items = getattr(result, "items", None)
    _total = getattr(result, "total", None)
    logger.debug(
        "[GET /users] returning %s items (total=%s)",
        len(_items) if _items is not None else "?",
        _total if _total is not None else "?",
    )
    return result


@user_router.get(
    "/{user_id}",
    response_model=UserBaseResponseDTO,
    summary="Obtener usuario por ID",
)
async def get_user(
    user_id: str,
    use_case: GetUserByIdUseCase = Depends(get_user_by_id_use_case),
) -> UserBaseResponseDTO:
    """Obtiene un usuario específico por su identificador."""
    logger.info("[GET /users/%s] request", user_id)
    user = await use_case.execute(str(user_id))
    logger.debug("[GET /users/%s] found=%s", user_id, bool(user))
    return user


@user_router.put("/{user_id}", response_model=UserBaseResponseDTO)
async def update_user(
    user_id: str,
    payload: UpdateUserRequestDTO,
    repo: IUserRepository = Depends(get_user_repository),
    password_hasher: IPasswordHasher = Depends(get_password_hasher),
) -> UserBaseResponseDTO:
    """Actualiza email/username/role/password (solo campos enviados)."""
    mapper = UserBidirectionalMapper()
    existing = await repo.get_by_id(user_id)
    if not existing:
        raise HTTPException(status_code=404, detail="User not found")

    # Mutar la entidad existente solo con los campos presentes
    if payload.email is not None:
        existing.email = payload.email
    if payload.username is not None:
        existing.username = payload.username
    if payload.role is not None:
        existing.role = payload.role
    if payload.password is not None:
        existing.hashed_password = password_hasher.hash(payload.password)

    updated = await repo.update(user_id, existing)
    return mapper.entity_to_dto(updated)


@user_router.delete("/{user_id}")
async def delete_user(
    user_id: str,
    repo: IUserRepository = Depends(get_user_repository),
):
    existing = await repo.get_by_id(user_id)
    if not existing:
        raise HTTPException(status_code=404, detail="User not found")
    await repo.delete(user_id)
    return {"deleted": True}
