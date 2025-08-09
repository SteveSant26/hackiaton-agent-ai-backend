from application.mixins import EntityToDTOMapper
from domain.entities.app_info import AppInfoEntity
from domain.repositories.app_info_repository import IAppInfoRepository
from dtos.request.app_info_request import UpdateAppInfoRequestDTO
from dtos.response.app_info_response import AppInfoResponseDTO

from ..base_use_case import BaseUseCase


class UpdateAppInfoUseCase(BaseUseCase[UpdateAppInfoRequestDTO, AppInfoResponseDTO]):
    def __init__(
        self, app_info_repo: IAppInfoRepository, app_info_mapper: EntityToDTOMapper
    ):
        super().__init__()
        self.app_info_repo = app_info_repo
        self.app_info_mapper = app_info_mapper

    async def execute(self, dto: UpdateAppInfoRequestDTO) -> AppInfoResponseDTO:
        entity = AppInfoEntity(
            app_info_id="",
            site_name=dto.site_name,
            site_icon=dto.site_icon,
            site_logo=dto.site_logo,
        )
        updated = await self.app_info_repo.update_app_info(entity)
        return self.app_info_mapper.entity_to_dto(updated)
