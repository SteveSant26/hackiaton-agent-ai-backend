from typing import Optional

from application.mixins.logging_mixin import LoggingMixin
from application.mappers.persistence.app_info_persistence_mapper import (
    AppInfoPersistenceMapper,
)
from domain.entities import AppInfoEntity
from domain.repositories.app_info_repository import IAppInfoRepository
from infrastructure.db.beanie_models.app_info_document import AppInfoDocument


class BeanieAppInfoRepository(IAppInfoRepository, LoggingMixin):
    def __init__(self):
        self.mapper = AppInfoPersistenceMapper()

    async def get_app_info(self) -> Optional[AppInfoEntity]:
        self.logger.info("Fetching app info from Beanie")
        doc = await AppInfoDocument.find_one({})
        if not doc:
            return None
        return self.mapper.to_entity(doc)
