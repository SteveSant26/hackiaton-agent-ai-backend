from application.mixins.dto_mapper_mixin import EntityToDTOMapper
from application.use_cases.base_use_case import BaseGetByIdUseCase
from domain.exceptions import UserNotFoundError
from domain.repositories import IUserRepository
from dtos.response.user.user_response import UserBaseResponseDTO


class GetUserByIdUseCase(BaseGetByIdUseCase[UserBaseResponseDTO]):
    """Caso de uso para obtener un usuario por ID."""

    def __init__(self, user_repo: IUserRepository, user_mapper: EntityToDTOMapper):
        super().__init__(user_repo, user_mapper)

    def _get_not_found_exception(self, entity_id: str) -> Exception:
        """Obtiene la excepción para usuario no encontrado."""
        return UserNotFoundError(f"User with ID {entity_id} not found")
