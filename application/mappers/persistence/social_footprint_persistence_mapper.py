from __future__ import annotations

from application.mixins.logging_mixin import LoggingMixin
from domain.entities.social_footprint import SocialFootprint
from domain.interfaces.persistence_mapper import IPersistenceMapper
from infrastructure.db.beanie_models.social_footprint_document import SocialFootprintDocument


class SocialFootprintPersistenceMapper(
    LoggingMixin, IPersistenceMapper[SocialFootprint, SocialFootprintDocument]
):
    """
    Mapper de persistencia: documento Mongo <-> SocialFootprint entity.
    """

    def to_entity(self, doc: SocialFootprintDocument) -> SocialFootprint:
        """Convierte documento MongoDB a entidad SocialFootprint."""
        return SocialFootprint(
            platform=doc.platform,
            identifier=doc.identifier,
            ok=doc.ok,
            error=doc.error,
            data=doc.data or {},
            fetched_at=doc.fetched_at,
        )

    def to_document(self, entity: SocialFootprint) -> SocialFootprintDocument:
        """Convierte entidad SocialFootprint a documento MongoDB."""
        return SocialFootprintDocument(
            platform=entity.platform,
            identifier=entity.identifier,
            company_tax_id=entity.data.get("company_tax_id"),
            ok=entity.ok,
            error=entity.error,
            data=entity.data,
            fetched_at=entity.fetched_at,
        )


__all__ = ["SocialFootprintPersistenceMapper"]
