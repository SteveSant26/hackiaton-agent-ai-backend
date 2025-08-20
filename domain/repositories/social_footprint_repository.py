from __future__ import annotations

from abc import ABC, abstractmethod
from typing import List, Optional

from domain.entities.social_footprint import SocialFootprint


class ISocialFootprintRepository(ABC):
    """
    Interfaz del repositorio para SocialFootprint.
    """

    @abstractmethod
    async def save(self, footprint: SocialFootprint) -> SocialFootprint:
        """
        Guarda un footprint de red social.
        
        Args:
            footprint: SocialFootprint a guardar
            
        Returns:
            SocialFootprint guardado
        """
        pass

    @abstractmethod
    async def save_many(self, footprints: List[SocialFootprint]) -> List[SocialFootprint]:
        """
        Guarda múltiples footprints de redes sociales.
        
        Args:
            footprints: Lista de SocialFootprint a guardar
            
        Returns:
            Lista de SocialFootprint guardados
        """
        pass

    @abstractmethod
    async def find_by_platform_and_identifier(
        self, platform: str, identifier: str
    ) -> Optional[SocialFootprint]:
        """
        Busca un footprint por plataforma e identificador.
        
        Args:
            platform: Plataforma (facebook, instagram, linkedin, x)
            identifier: Identificador (username, id, url)
            
        Returns:
            SocialFootprint si existe, None en caso contrario
        """
        pass

    @abstractmethod
    async def find_by_company_tax_id(self, company_tax_id: str) -> List[SocialFootprint]:
        """
        Busca todos los footprints asociados a una empresa por RUC.
        
        Args:
            company_tax_id: RUC de la empresa
            
        Returns:
            Lista de SocialFootprint asociados a la empresa
        """
        pass

    @abstractmethod
    async def delete_by_platform_and_identifier(
        self, platform: str, identifier: str
    ) -> bool:
        """
        Elimina un footprint por plataforma e identificador.
        
        Args:
            platform: Plataforma
            identifier: Identificador
            
        Returns:
            True si se eliminó, False en caso contrario
        """
        pass


__all__ = ["ISocialFootprintRepository"]
