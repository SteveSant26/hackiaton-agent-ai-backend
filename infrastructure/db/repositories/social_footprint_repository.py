from __future__ import annotations

from typing import List, Optional

from application.mappers.persistence.social_footprint_persistence_mapper import (
    SocialFootprintPersistenceMapper,
)
from application.mixins.logging_mixin import LoggingMixin
from domain.entities.social_footprint import SocialFootprint
from domain.repositories.social_footprint_repository import ISocialFootprintRepository
from infrastructure.db.beanie_models.social_footprint_document import (
    SocialFootprintDocument,
)


class SocialFootprintRepository(LoggingMixin, ISocialFootprintRepository):
    """
    Implementación del repositorio para SocialFootprint usando MongoDB con Beanie.
    """

    def __init__(self):
        self.mapper = SocialFootprintPersistenceMapper()

    async def save(self, footprint: SocialFootprint) -> SocialFootprint:
        """Guarda un footprint de red social."""
        self.logger.info(
            "Saving social footprint: platform=%s, identifier=%s",
            footprint.platform,
            footprint.identifier,
        )

        doc = self.mapper.to_document(footprint)
        saved_doc = await doc.save()

        self.logger.debug("Social footprint saved with ID: %s", saved_doc.id)
        return self.mapper.to_entity(saved_doc)

    async def save_many(
        self, footprints: List[SocialFootprint]
    ) -> List[SocialFootprint]:
        """Guarda múltiples footprints de redes sociales."""
        if not footprints:
            return []

        self.logger.info("Saving %d social footprints", len(footprints))

        docs = [self.mapper.to_document(fp) for fp in footprints]
        result = await SocialFootprintDocument.insert_many(docs)

        self.logger.debug("Saved %d social footprints", len(footprints))

        # Re-fetch the saved documents to get complete data including IDs
        saved_docs = await SocialFootprintDocument.find(
            {"_id": {"$in": result.inserted_ids}}
        ).to_list()

        return [self.mapper.to_entity(doc) for doc in saved_docs]

    async def find_by_platform_and_identifier(
        self, platform: str, identifier: str
    ) -> Optional[SocialFootprint]:
        """Busca un footprint por plataforma e identificador."""
        self.logger.debug(
            "Finding social footprint: platform=%s, identifier=%s", platform, identifier
        )

        doc = await SocialFootprintDocument.find_one(
            SocialFootprintDocument.platform == platform,
            SocialFootprintDocument.identifier == identifier,
        )

        if doc:
            self.logger.debug("Found social footprint with ID: %s", doc.id)
            return self.mapper.to_entity(doc)

        self.logger.debug("Social footprint not found")
        return None

    async def find_by_company_tax_id(
        self, company_tax_id: str
    ) -> List[SocialFootprint]:
        """Busca todos los footprints asociados a una empresa por RUC."""
        self.logger.debug("Finding social footprints for company: %s", company_tax_id)

        docs = await SocialFootprintDocument.find(
            SocialFootprintDocument.company_tax_id == company_tax_id
        ).to_list()

        self.logger.debug("Found %d social footprints for company", len(docs))
        return [self.mapper.to_entity(doc) for doc in docs]

    async def delete_by_platform_and_identifier(
        self, platform: str, identifier: str
    ) -> bool:
        """Elimina un footprint por plataforma e identificador."""
        self.logger.info(
            "Deleting social footprint: platform=%s, identifier=%s",
            platform,
            identifier,
        )

        result = await SocialFootprintDocument.find_one(
            SocialFootprintDocument.platform == platform,
            SocialFootprintDocument.identifier == identifier,
        ).delete()

        success = result.deleted_count > 0 if result else False
        self.logger.debug("Social footprint deletion result: %s", success)
        return success

    async def upsert_by_platform_and_identifier(
        self, footprint: SocialFootprint
    ) -> SocialFootprint:
        """
        Actualiza o inserta un footprint basado en plataforma e identificador.

        Args:
            footprint: SocialFootprint a actualizar o insertar

        Returns:
            SocialFootprint guardado
        """
        existing = await self.find_by_platform_and_identifier(
            footprint.platform, footprint.identifier
        )

        if existing:
            self.logger.debug(
                "Updating existing social footprint: %s/%s",
                footprint.platform,
                footprint.identifier,
            )
            # Actualizar el documento existente
            doc = self.mapper.to_document(footprint)
            SocialFootprintDocument.find_one(
                SocialFootprintDocument.platform == footprint.platform,
                SocialFootprintDocument.identifier == footprint.identifier,
            ).update({"$set": doc.model_dump(exclude={"id"})})

            # Buscar el documento actualizado
            updated_doc = await SocialFootprintDocument.find_one(
                SocialFootprintDocument.platform == footprint.platform,
                SocialFootprintDocument.identifier == footprint.identifier,
            )

            if updated_doc:
                return self.mapper.to_entity(updated_doc)
            else:
                # Fallback en caso de que no se encuentre el documento actualizado
                return footprint
        else:
            self.logger.debug(
                "Inserting new social footprint: %s/%s",
                footprint.platform,
                footprint.identifier,
            )
            return await self.save(footprint)


__all__ = ["SocialFootprintRepository"]
