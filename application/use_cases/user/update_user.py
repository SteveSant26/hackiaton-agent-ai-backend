from application.mixins.dto_mapper_mixin import BidirectionalMapper
from domain.exceptions import UserNotFoundError
from domain.interfaces import IPasswordHasher
from domain.interfaces.base_use_case import BaseUseCase
from domain.repositories import IUserRepository
from dtos.request.user.update_user_request_dto import UpdateUserRequestDTO
from dtos.response.user.user_response import UserBaseResponseDTO


class UpdateUserUseCase(BaseUseCase[UpdateUserRequestDTO, UserBaseResponseDTO]):
    """Caso de uso para actualizar parcialmente un usuario.

    Solo se actualizan los campos presentes en el payload. Si el usuario no existe
    se lanza UserNotFoundError (excepción de dominio).
    """

    def __init__(
        self,
        user_repo: IUserRepository,
        user_mapper: BidirectionalMapper,
        password_hasher: IPasswordHasher,
    ) -> None:
        self._user_repo = user_repo
        self._mapper = user_mapper
        self._password_hasher = password_hasher

    async def execute(
        self, user_id: str, payload: UpdateUserRequestDTO
    ) -> UserBaseResponseDTO:
        entity = await self._user_repo.get_by_id(user_id)
        if not entity:
            raise UserNotFoundError(f"User with ID {user_id} not found")

        # Actualizar campos opcionales
        if payload.email is not None:
            entity.email = payload.email
        if payload.username is not None:
            entity.username = payload.username
        if payload.role is not None:
            entity.role = payload.role
        if payload.password is not None:
            entity.hashed_password = self._password_hasher.hash(payload.password)

        updated = await self._user_repo.update(user_id, entity)
        return self._mapper.entity_to_dto(updated)


__all__ = ["UpdateUserUseCase"]
