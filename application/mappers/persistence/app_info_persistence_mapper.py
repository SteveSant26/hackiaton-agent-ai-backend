from beanie import PydanticObjectId

from application.mixins.logging_mixin import LoggingMixin
from domain.entities.app_info import AppInfoEntity
from domain.interfaces.persistence_mapper import IPersistenceMapper
from infrastructure.db.beanie_models.app_info_document import AppInfoDocument


class AppInfoPersistenceMapper(
    LoggingMixin, IPersistenceMapper[AppInfoEntity, AppInfoDocument]
):
    """Mapper de persistencia: documento Mongo <-> AppInfoEntity."""

    def to_entity(self, doc: AppInfoDocument) -> AppInfoEntity:
        return AppInfoEntity(
            app_info_id=str(doc.id),
            site_name=doc.site_name,
            site_icon=doc.site_icon,
            site_logo=doc.site_logo,
        )

    def to_document(self, entity: AppInfoEntity) -> AppInfoDocument:
        doc = AppInfoDocument(
            site_name=entity.site_name,
            site_icon=entity.site_icon,
            site_logo=entity.site_logo,
        )
        if entity.app_info_id:
            try:
                doc.id = PydanticObjectId(entity.app_info_id)  # type: ignore[attr-defined]
            except Exception:
                pass
        return doc
