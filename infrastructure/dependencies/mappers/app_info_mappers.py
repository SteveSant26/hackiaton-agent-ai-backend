from application.mappers import AppInfoEntityToDTOMapper
from application.mixins.dto_mapper_mixin import EntityToDTOMapper


def get_app_info_mapper() -> EntityToDTOMapper:
    """
    Proveedor para el mapper de información de la aplicación.

    Returns:
        EntityToDTOMapper: Mapper de AppInfoEntity a AppInfoResponseDTO
    """
    return AppInfoEntityToDTOMapper()


# Exportar todos los proveedores
__all__ = [
    "get_app_info_mapper",
]
