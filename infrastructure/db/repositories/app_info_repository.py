from typing import Optional

from beanie.exceptions import CollectionWasNotInitialized

from application.mappers.persistence.app_info_persistence_mapper import (
    AppInfoPersistenceMapper,
)
from application.mixins.logging_mixin import LoggingMixin
from domain.entities import AppInfoEntity
from domain.repositories.app_info_repository import IAppInfoRepository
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

    async def update_app_info(self, entity: AppInfoEntity) -> AppInfoEntity:
        self.logger.info("Updating app info in Beanie")
        if not is_beanie_initialized():
            raise RuntimeError("Database not initialized")
        # We keep a single document model. Upsert by id if present, else first doc.
        existing = None
        try:
            existing = await AppInfoDocument.find_one({})
        except CollectionWasNotInitialized:
            existing = None
        if existing:
            existing.site_name = entity.site_name
            existing.site_icon = entity.site_icon
            existing.site_logo = entity.site_logo
            await existing.save()
            return self.mapper.to_entity(existing)
        # Create new
        doc = self.mapper.to_document(entity)
        await doc.insert()
        return self.mapper.to_entity(doc)
