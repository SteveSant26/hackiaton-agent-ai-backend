from application.mixins import LoggingMixin
from application.mixins import EntityToDTOMapper
from domain.entities.app_info import AppInfoEntity
from dtos.response.app_info_response import AppInfoResponseDTO


class AppInfoEntityToDTOMapper(
    EntityToDTOMapper[AppInfoEntity, AppInfoResponseDTO], LoggingMixin
):
    """Convierte AppInfoEntity a AppInfoResponseDTO."""

    def __init__(self):
        super().__init__()

    def to_dto(self, entity: AppInfoEntity) -> AppInfoResponseDTO:
        """Convierte AppInfoEntity a AppInfoResponseDTO."""
        self.logger.debug("Converting appInfoEntity to AppInfoResponseDTO")

        dto = AppInfoResponseDTO(
            site_name=entity.site_name,
            site_icon=entity.site_icon,
            site_logo=entity.site_logo,
            created_at=entity.created_at,
            updated_at=entity.updated_at,
        )

        self.logger.debug("Successfully converted AppInfoEntity to AppInfoResponseDTO")
        return dto
