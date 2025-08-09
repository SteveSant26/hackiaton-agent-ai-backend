from application.mappers.user.user_mapper import UserBidirectionalMapper
from application.mixins.dto_mapper_mixin import BidirectionalMapper


def get_user_bidireccional_mapper() -> BidirectionalMapper:
    """
    Proveedor para el mapper de usuario.

    Returns:
        BidirectionalMapper: Mapper de UserEntity a UserResponseDTO y viceversa
    """
    return UserBidirectionalMapper()


__all__ = [
    "get_user_bidireccional_mapper",
]
