from application.mappers.auth.login_assembler import LoginResponseAssembler
from application.mappers.user.user_mapper import UserEntityToDTOMapper
from application.mixins.dto_mapper_mixin import EntityToDTOMapper


def get_user_mapper() -> EntityToDTOMapper:
    """
    Proveedor para el mapper de usuario.

    Returns:
        EntityToDTOMapper: Mapper de UserEntity a UserResponseDTO
    """
    return UserEntityToDTOMapper()


def get_user_registration_mapper() -> EntityToDTOMapper:
    """
    Proveedor para el mapper de registro de usuario.

    Returns:
        EntityToDTOMapper: Mapper de UserEntity a UserBaseResponseDTO
    """
    return UserEntityToDTOMapper()


def get_login_assembler() -> LoginResponseAssembler:
    """
    Proveedor para el ensamblador de respuesta de login.

    Returns:
        LoginResponseAssembler: Ensambla LoginResponseDTO a partir de UserEntity y TokenData
    """
    return LoginResponseAssembler()


# Exportar todos los proveedores
__all__ = [
    "get_user_mapper",
    "get_user_registration_mapper",
    "get_login_assembler",
]
