from __future__ import annotations

from typing import Any, Dict, List, Optional

from application.mixins.logging_mixin import LoggingMixin
from application.services.digital_reputation_service import DigitalReputationService
from domain.entities.company import CompanyEntity
from domain.entities.social_footprint import SocialFootprint
from domain.repositories.company_repository import ICompanyRepository
from domain.repositories.social_footprint_repository import ISocialFootprintRepository
from infrastructure.scrappers.social_networks.facebook_client import FacebookClient
from infrastructure.scrappers.social_networks.instagram_client import InstagramClient
from infrastructure.scrappers.social_networks.linkedin_client import LinkedInCompanyClient
from infrastructure.scrappers.social_networks.x_client import XClient


class SocialReputationOrchestrator(LoggingMixin):
    """
    Orquestador que coordina el proceso completo de:
    1. Scraping de redes sociales
    2. Cálculo de reputación digital
    3. Persistencia de footprints y actualización de empresa
    """

    def __init__(
        self,
        social_footprint_repo: ISocialFootprintRepository,
        company_repo: ICompanyRepository,
        reputation_service: Optional[DigitalReputationService] = None,
    ):
        self.social_footprint_repo = social_footprint_repo
        self.company_repo = company_repo
        self.reputation_service = reputation_service or DigitalReputationService()
        
        # Inicializar clientes de scraping
        self.scrapers = {
            "facebook": FacebookClient(),
            "instagram": InstagramClient(),
            "x": XClient(),
            "linkedin": LinkedInCompanyClient(),
        }

    async def process_company_social_reputation(
        self,
        company_tax_id: str,
        social_handles: Dict[str, str],
        update_company: bool = True,
    ) -> Dict[str, Any]:
        """
        Procesa la reputación social completa de una empresa.

        Args:
            company_tax_id: RUC de la empresa
            social_handles: Dict con plataforma -> handle/identifier
                           Ej: {"facebook": "empresa123", "instagram": "@empresa", "x": "empresa_x"}
            update_company: Si debe actualizar la entidad empresa con el resultado

        Returns:
            Dict con los resultados del procesamiento
        """
        self.logger.info(
            "Processing social reputation for company %s with handles: %s",
            company_tax_id,
            social_handles,
        )

        # Paso 1: Hacer scraping de todas las plataformas
        footprints = await self._scrape_all_platforms(social_handles, company_tax_id)

        # Paso 2: Persistir los footprints
        saved_footprints = await self._persist_footprints(footprints, company_tax_id)

        # Paso 3: Calcular reputación digital
        reputation_result = self.reputation_service.calculate_reputation(saved_footprints)

        # Paso 4: Actualizar empresa si está habilitado
        updated_company = None
        if update_company:
            updated_company = await self._update_company_reputation(
                company_tax_id, reputation_result
            )

        result = {
            "company_tax_id": company_tax_id,
            "footprints_processed": len(saved_footprints),
            "successful_footprints": len([fp for fp in saved_footprints if fp.ok]),
            "reputation": {
                "score": reputation_result.score,
                "label": reputation_result.label,
                "platforms": reputation_result.platforms,
                "followers_total": reputation_result.followers_total,
                "engagement_total": reputation_result.engagement_total,
                "verified_count": reputation_result.verified_count,
            },
            "company_updated": updated_company is not None,
        }

        self.logger.info(
            "Social reputation processing completed for %s: score=%.4f, label=%s",
            company_tax_id,
            reputation_result.score,
            reputation_result.label,
        )

        return result

    async def _scrape_all_platforms(
        self, social_handles: Dict[str, str], company_tax_id: str
    ) -> List[SocialFootprint]:
        """Realiza scraping de todas las plataformas especificadas."""
        footprints = []

        for platform, identifier in social_handles.items():
            if platform not in self.scrapers:
                self.logger.warning(
                    "Unsupported platform '%s' for company %s", platform, company_tax_id
                )
                continue

            try:
                self.logger.debug(
                    "Scraping %s/%s for company %s", platform, identifier, company_tax_id
                )
                
                scraper = self.scrapers[platform]
                footprint = await scraper.fetch(identifier)
                
                # Asociar con la empresa
                footprint.data["company_tax_id"] = company_tax_id
                
                footprints.append(footprint)
                
                self.logger.debug(
                    "Scraping completed for %s/%s: success=%s",
                    platform,
                    identifier,
                    footprint.ok,
                )

            except Exception as e:
                self.logger.error(
                    "Error scraping %s/%s for company %s: %s",
                    platform,
                    identifier,
                    company_tax_id,
                    str(e),
                )
                # Crear footprint con error
                error_footprint = SocialFootprint(
                    platform=platform,
                    identifier=identifier,
                    ok=False,
                    error="scraping_error",
                    data={"company_tax_id": company_tax_id, "error_detail": str(e)},
                )
                footprints.append(error_footprint)

        return footprints

    async def _persist_footprints(
        self, footprints: List[SocialFootprint], company_tax_id: str
    ) -> List[SocialFootprint]:
        """Persiste los footprints en la base de datos."""
        if not footprints:
            return []

        self.logger.debug("Persisting %d footprints for company %s", len(footprints), company_tax_id)

        # Agregar company_tax_id a los footprints si no lo tienen
        for fp in footprints:
            if "company_tax_id" not in fp.data:
                fp.data["company_tax_id"] = company_tax_id

        try:
            saved_footprints = await self.social_footprint_repo.save_many(footprints)
            self.logger.info("Successfully persisted %d footprints", len(saved_footprints))
            return saved_footprints
        except Exception as e:
            self.logger.error("Error persisting footprints: %s", str(e))
            # Retornar los footprints originales en caso de error de persistencia
            return footprints

    async def _update_company_reputation(
        self, company_tax_id: str, reputation_result
    ) -> Optional[CompanyEntity]:
        """Actualiza la reputación de la empresa en la base de datos."""
        try:
            # Buscar la empresa por tax_id
            company = await self.company_repo.get_by_id(company_tax_id)
            if not company:
                self.logger.warning("Company %s not found for reputation update", company_tax_id)
                return None

            # Actualizar con los resultados de reputación
            updated_company = self.reputation_service.update_company_reputation(
                company, reputation_result
            )

            # Guardar los cambios usando update
            saved_company = await self.company_repo.update(company_tax_id, updated_company)
            
            self.logger.info(
                "Updated company %s reputation: score=%.4f, label=%s",
                company_tax_id,
                reputation_result.score,
                reputation_result.label,
            )
            
            return saved_company

        except Exception as e:
            self.logger.error(
                "Error updating company %s reputation: %s", company_tax_id, str(e)
            )
            return None

    async def get_company_footprints(self, company_tax_id: str) -> List[SocialFootprint]:
        """
        Obtiene todos los footprints existentes para una empresa.
        
        Args:
            company_tax_id: RUC de la empresa
            
        Returns:
            Lista de SocialFootprint de la empresa
        """
        return await self.social_footprint_repo.find_by_company_tax_id(company_tax_id)


__all__ = ["SocialReputationOrchestrator"]
