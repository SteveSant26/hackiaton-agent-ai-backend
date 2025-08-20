from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Protocol

from domain.entities.social_footprint import SocialFootprint


class SocialScraperPort(ABC):
    """Puerto para scrapers de redes sociales (por plataforma).

    No introduce dependencias a infraestructura. Devuelve `SocialFootprint` ya
    normalizado en todas las implementaciones.
    """

    platform: str  # nombre corto: facebook | instagram | linkedin | tiktok | x

    @abstractmethod
    async def fetch(self, identifier: str) -> SocialFootprint:  # pragma: no cover - interface
        raise NotImplementedError


class SupportsBatch(Protocol):  # opcional
    async def fetch_many(self, identifiers: list[str]) -> list[SocialFootprint]: ...


__all__ = ["SocialScraperPort", "SupportsBatch"]
