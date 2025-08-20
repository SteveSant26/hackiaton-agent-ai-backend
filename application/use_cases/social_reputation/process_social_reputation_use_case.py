from __future__ import annotations

from typing import Any, Dict

from application.common import BaseUseCase
from application.services.social_reputation_orchestrator import SocialReputationOrchestrator
from domain.repositories.company_repository import ICompanyRepository
from domain.repositories.social_footprint_repository import ISocialFootprintRepository
from dtos.request.social_reputation_request import SocialReputationRequest
from dtos.response.social_reputation_response import SocialReputationResponse


class ProcessSocialReputationUseCase(BaseUseCase):
    """
    Caso de uso para procesar la reputación digital de una empresa
    a partir de sus redes sociales.
    """

    def __init__(
        self,
        social_footprint_repo: ISocialFootprintRepository,
        company_repo: ICompanyRepository,
    ):
        self.orchestrator = SocialReputationOrchestrator(
            social_footprint_repo=social_footprint_repo,
            company_repo=company_repo,
        )

    async def execute(self, request: SocialReputationRequest) -> SocialReputationResponse:
        """
        Ejecuta el procesamiento de reputación digital.
        
        Args:
            request: Datos de la solicitud con RUC y handles de redes sociales
            
        Returns:
            SocialReputationResponse con los resultados del procesamiento
        """
        self.logger.info(
            "Processing social reputation for company %s with %d platforms",
            request.company_tax_id,
            len(request.social_handles),
        )

        try:
            # Procesar reputación usando el orquestador
            result = await self.orchestrator.process_company_social_reputation(
                company_tax_id=request.company_tax_id,
                social_handles=request.social_handles,
                update_company=True,
            )

            response = SocialReputationResponse(
                success=True,
                company_tax_id=result["company_tax_id"],
                reputation_score=result["reputation"]["score"],
                reputation_label=result["reputation"]["label"],
                platforms_processed=result["reputation"]["platforms"],
                footprints_processed=result["footprints_processed"],
                successful_footprints=result["successful_footprints"],
                company_updated=result["company_updated"],
                details=result["reputation"],
            )

            self.logger.info(
                "Social reputation processing completed successfully for %s: score=%.4f",
                request.company_tax_id,
                response.reputation_score,
            )

            return response

        except Exception as e:
            self.logger.error(
                "Error processing social reputation for %s: %s",
                request.company_tax_id,
                str(e),
                exc_info=True,
            )

            return SocialReputationResponse(
                success=False,
                company_tax_id=request.company_tax_id,
                error_message=str(e),
                reputation_score=0.0,
                reputation_label="Error",
                platforms_processed=[],
                footprints_processed=0,
                successful_footprints=0,
                company_updated=False,
            )


__all__ = ["ProcessSocialReputationUseCase"]
