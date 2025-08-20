from __future__ import annotations

from abc import ABC, abstractmethod
from typing import List, TYPE_CHECKING

from domain.entities.company import CompanyEntity
from domain.entities.social_footprint import SocialFootprint

if TYPE_CHECKING:
    from application.services.digital_reputation_service import ReputationResult


class IDigitalReputationService(ABC):
    """
    Interfaz para el servicio de reputación digital.
    """
    
    @abstractmethod
    def calculate_reputation(self, footprints: List[SocialFootprint]) -> ReputationResult:
        """
        Calcula la reputación digital a partir de los footprints de redes sociales.
        
        Args:
            footprints: Lista de SocialFootprint de diferentes plataformas
            
        Returns:
            ReputationResult con score, label y métricas agregadas
        """
        pass
    
    @abstractmethod
    def update_company_reputation(
        self, company_entity: CompanyEntity, result: ReputationResult
    ) -> CompanyEntity:
        """
        Actualiza la entidad de empresa con los resultados de reputación digital.
        
        Args:
            company_entity: Entidad de empresa a actualizar
            result: Resultado del cálculo de reputación
            
        Returns:
            CompanyEntity actualizada
        """
        pass


__all__ = ["IDigitalReputationService"]
