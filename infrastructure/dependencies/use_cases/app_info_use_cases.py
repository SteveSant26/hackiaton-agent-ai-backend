from fastapi import Depends

from application.mixins.dto_mapper_mixin import EntityToDTOMapper
from application.use_cases.app_info.get_app_info_use_case import \
    GetAppInfoUseCase
from application.use_cases.app_info.update_app_info_use_case import \
    UpdateAppInfoUseCase
from domain.repositories.app_info_repository import IAppInfoRepository

from ..mappers import get_app_info_mapper
from ..repositories import get_app_info_repository


def get_app_info_use_case(
    app_info_repo: IAppInfoRepository = Depends(get_app_info_repository),
    app_info_mapper: EntityToDTOMapper = Depends(get_app_info_mapper),
) -> GetAppInfoUseCase:
    return GetAppInfoUseCase(
        app_info_repo=app_info_repo, app_info_mapper=app_info_mapper
    )


def get_update_app_info_use_case(
    app_info_repo: IAppInfoRepository = Depends(get_app_info_repository),
    app_info_mapper: EntityToDTOMapper = Depends(get_app_info_mapper),
) -> UpdateAppInfoUseCase:
    return UpdateAppInfoUseCase(
        app_info_repo=app_info_repo, app_info_mapper=app_info_mapper
    )
