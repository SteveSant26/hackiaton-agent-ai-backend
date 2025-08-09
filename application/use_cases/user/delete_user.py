from application.use_cases.base_use_case import BaseUseCase
from domain.exceptions import UserNotFoundError
from domain.repositories import IUserRepository


class DeleteUserUseCase(BaseUseCase[str, bool]):
    """Caso de uso para eliminar un usuario por ID."""

    def __init__(self, user_repo: IUserRepository) -> None:
        self._user_repo = user_repo

    async def execute(self, user_id: str) -> bool:
        entity = await self._user_repo.get_by_id(user_id)
        if not entity:
            raise UserNotFoundError(f"User with ID {user_id} not found")
        await self._user_repo.delete(user_id)
        return True


__all__ = ["DeleteUserUseCase"]
