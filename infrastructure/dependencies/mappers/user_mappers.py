from application.mappers.user.user_mapper import UserEntityToDTOMapper
from application.mixins.dto_mapper_mixin import EntityToDTOMapper


def get_user_mapper() -> EntityToDTOMapper:
    """
    Proveedor para el mapper de usuario.

    Returns:
        EntityToDTOMapper: Mapper de UserEntity a UserResponseDTO
    """
    return UserEntityToDTOMapper()


__all__ = [
    "get_user_mapper",
]
