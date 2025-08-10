from fastapi import APIRouter, Depends, Request

from api.http.common import (PaginationParams, SortParams,
                             get_pagination_params, get_sort_params)
from api.http.common.response_utils import handle_paginated_request
from application.use_cases.user import (DeleteUserUseCase, GetAllUsersUseCase,
                                        GetUserByIdUseCase, UpdateUserUseCase)
from dtos import PaginatedResponseDTO
from dtos.request.user import UpdateUserRequestDTO
from dtos.response.user import UserBaseResponseDTO
from infrastructure.dependencies import (get_all_users_use_case,
                                         get_delete_user_use_case,
                                         get_update_user_use_case,
                                         get_user_by_id_use_case)
from infrastructure.logging import get_logger

from ..common.filters.specific_filters import (UserFilterParams,
                                               get_user_filter_params)

logger = get_logger("routes.user")
user_router = APIRouter(prefix="/users", tags=["user"])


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


@user_router.put(
    "/{user_id}",
    response_model=UserBaseResponseDTO,
    summary="Actualizar usuario",
    responses={404: {"description": "User not found"}},
)
async def update_user(
    user_id: str,
    payload: UpdateUserRequestDTO,
    use_case: UpdateUserUseCase = Depends(get_update_user_use_case),
) -> UserBaseResponseDTO:
    logger.info(
        "[PUT /users/%s] updating fields=%s",
        user_id,
        payload.model_dump(exclude_none=True).keys(),
    )
    updated = await use_case.execute(user_id, payload)
    logger.debug("[PUT /users/%s] updated", user_id)
    return updated


@user_router.delete(
    "/{user_id}",
    summary="Eliminar usuario",
    responses={404: {"description": "User not found"}},
)
async def delete_user(
    user_id: str,
    use_case: DeleteUserUseCase = Depends(get_delete_user_use_case),
):
    logger.info("[DELETE /users/%s] request", user_id)
    await use_case.execute(user_id)
    logger.debug("[DELETE /users/%s] deleted", user_id)
    return {"deleted": True}
