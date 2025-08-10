from fastapi import Depends

from application.mixins.dto_mapper_mixin import (BidirectionalMapper,
                                                 EntityToDTOMapper)
from application.use_cases.user import (DeleteUserUseCase, GetAllUsersUseCase,
                                        GetUserByIdUseCase, UpdateUserUseCase)
from domain.repositories import IUserRepository

from ..mappers import get_user_bidireccional_mapper
from ..repositories import get_user_repository
from ..services.auth_services import get_password_hasher


def get_all_users_use_case(
    user_repo: IUserRepository = Depends(get_user_repository),
    user_mapper: EntityToDTOMapper = Depends(get_user_bidireccional_mapper),
) -> GetAllUsersUseCase:
    """
    Proveedor para el caso de uso de obtener todos los usuarios.

    Args:
        user_repo: Repositorio de usuarios inyectado
    user_mapper: Mapper de usuario inyectado

    Returns:
        GetAllUsersUseCase: Caso de uso configurado
    """
    return GetAllUsersUseCase(user_repo=user_repo, user_mapper=user_mapper)


def get_user_by_id_use_case(
    user_repo: IUserRepository = Depends(get_user_repository),
    user_mapper: EntityToDTOMapper = Depends(get_user_bidireccional_mapper),
) -> GetUserByIdUseCase:
    """
    Proveedor para el caso de uso de obtener usuario por ID.

    Args:
        user_repo: Repositorio de usuarios inyectado
    user_mapper: Mapper de usuario inyectado

    Returns:
        GetUserByIdUseCase: Caso de uso configurado
    """
    return GetUserByIdUseCase(user_repo=user_repo, user_mapper=user_mapper)


# Exportar todos los proveedores
def get_update_user_use_case(
    user_repo: IUserRepository = Depends(get_user_repository),
    user_mapper: BidirectionalMapper = Depends(get_user_bidireccional_mapper),
    password_hasher=Depends(get_password_hasher),
) -> UpdateUserUseCase:
    return UpdateUserUseCase(
        user_repo=user_repo,
        user_mapper=user_mapper,
        password_hasher=password_hasher,
    )


def get_delete_user_use_case(
    user_repo: IUserRepository = Depends(get_user_repository),
) -> DeleteUserUseCase:
    return DeleteUserUseCase(user_repo=user_repo)


__all__ = [
    "get_all_users_use_case",
    "get_user_by_id_use_case",
    "get_update_user_use_case",
    "get_delete_user_use_case",
]
