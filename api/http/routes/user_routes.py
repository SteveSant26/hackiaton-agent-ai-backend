
from fastapi import APIRouter, Depends, Request, HTTPException

from api.http.common import (PaginationParams, SortParams,
                             get_pagination_params, get_sort_params)
from api.http.common.response_utils import handle_paginated_request
from application.use_cases.user import GetAllUsersUseCase, GetUserByIdUseCase
from dtos import PaginatedResponseDTO
from dtos.response.user.user_response import UserBaseResponseDTO
from infrastructure.dependencies.use_cases import (get_all_users_use_case,
                                                   get_user_by_id_use_case)
from infrastructure.logging import get_logger
from infrastructure.dependencies.repositories.database_repos import get_user_repository
from domain.repositories import IUserRepository
from application.mappers.user import UserBidirectionalMapper
from dtos.request.user.user_request_dto import UserRegistrationRequestDTO
from dtos.request.user.update_user_request_dto import UpdateUserRequestDTO

from ..common.filters.specific_filters import (UserFilterParams,
                                               get_user_filter_params)

user_router = APIRouter(prefix="/users", tags=["Users"])


# Configurar logger
logger = get_logger("user_routes")


@user_router.get("/", response_model=PaginatedResponseDTO[UserBaseResponseDTO])
async def get_all_users(
    request: Request,
    pagination: PaginationParams = Depends(get_pagination_params),
    sort_params: SortParams = Depends(get_sort_params),
    filters: UserFilterParams = Depends(get_user_filter_params),
    use_case: GetAllUsersUseCase = Depends(get_all_users_use_case),
) -> PaginatedResponseDTO[UserBaseResponseDTO]:
    """
    Obtiene usuarios paginados con filtros opcionales.

    Query Parameters:
    - page: Número de página (default: 1)
    - limit: Elementos por página (default: 10, max: 100)
    - email: Filtrar por email (búsqueda parcial)
    - min_currency: Moneda virtual mínima
    - max_currency: Moneda virtual máxima
    """

    return await handle_paginated_request(
        endpoint_name="GET /users",
        request=request,
        pagination=pagination,
        sort_params=sort_params,
        filters=filters,
        use_case_execute=use_case.execute,
        logger=logger,
    )


@user_router.get("/{user_id}", response_model=UserBaseResponseDTO)
async def get_user(
    user_id: str,
    use_case: GetUserByIdUseCase = Depends(get_user_by_id_use_case),
) -> UserBaseResponseDTO:
    """
    Obtiene un usuario específico por ID.

    Args:
        user_id: ID del usuario a obtener
    """

    return await use_case.execute(str(user_id))


@user_router.put("/{user_id}", response_model=UserBaseResponseDTO)
async def update_user(
    user_id: str,
    payload: UpdateUserRequestDTO,
    repo: IUserRepository = Depends(get_user_repository),
) -> UserBaseResponseDTO:
    """Actualiza email/username/role/password (requieres payload consistente)."""
    mapper = UserBidirectionalMapper()
    # Build a partial entity for updating only provided fields
    # Note: hashing of password must occur in use case/service layer; here we trust upstream
    registration_like = UserRegistrationRequestDTO(
        email=payload.email or "",
        username=payload.username or "",
        role=payload.role,
        password=payload.password or "",
        confirm_password=payload.confirm_password or payload.password or "",
    ) if any([payload.email, payload.username, payload.role, payload.password]) else UserRegistrationRequestDTO(
        email="",
        username="",
        role=None,
        password="",
        confirm_password="",
    )
    entity = mapper.dto_to_entity(registration_like, user_id=user_id)
    updated = await repo.update(user_id, entity)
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
