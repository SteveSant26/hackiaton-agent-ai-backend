from typing import Optional

from application.mixins.logging_mixin import LoggingMixin
from application.mappers.persistence.app_info_persistence_mapper import (
    AppInfoPersistenceMapper,
)
from domain.entities import AppInfoEntity
from domain.repositories.app_info_repository import IAppInfoRepository
from beanie.exceptions import CollectionWasNotInitialized
from infrastructure.db.beanie_models.app_info_document import AppInfoDocument
from infrastructure.db.beanie_state import is_beanie_initialized


class BeanieAppInfoRepository(IAppInfoRepository, LoggingMixin):
    def __init__(self):
        self.mapper = AppInfoPersistenceMapper()

    async def get_app_info(self) -> Optional[AppInfoEntity]:
        self.logger.info("Fetching app info from Beanie")
        if not is_beanie_initialized():
            # DB is down or Beanie wasn't initialized; degrade gracefully
            self.logger.warning("Beanie is not initialized; returning no app info")
            return None
        try:
            doc = await AppInfoDocument.find_one({})
        except CollectionWasNotInitialized:
            self.logger.warning(
                "Beanie collection not initialized; returning no app info"
            )
            return None
        if not doc:
            return None
        return self.mapper.to_entity(doc)
