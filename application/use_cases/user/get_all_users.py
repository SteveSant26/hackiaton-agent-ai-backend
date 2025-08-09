from application.mixins.dto_mapper_mixin import EntityToDTOMapper
from application.use_cases.base_use_case import BasePaginatedUseCase
from domain.repositories import IUserRepository
from dtos.response.user.user_response import UserBaseResponseDTO


class GetAllUsersUseCase(BasePaginatedUseCase[UserBaseResponseDTO]):
    """Caso de uso para obtener todos los usuarios."""

    def __init__(self, user_repo: IUserRepository, user_mapper: EntityToDTOMapper):
        super().__init__(user_repo, user_mapper)
