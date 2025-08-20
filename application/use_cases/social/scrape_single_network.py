from __future__ import annotations

from typing import Dict

from application.use_cases.base_use_case import BaseUseCase
from domain.entities.social_footprint import SocialFootprint
from domain.interfaces.social_scraper_port import SocialScraperPort


class ScrapeSingleNetwork(BaseUseCase[Dict[str, str], SocialFootprint]):
    """Caso de uso: obtener footprint de una sola red.

    Input: { "platform": str, "identifier": str }
    Output: SocialFootprint
    """

    def __init__(self, scraper: SocialScraperPort):
        super().__init__()
        self.scraper = scraper

    async def execute(self, params: Dict[str, str]) -> SocialFootprint:
        identifier = (params or {}).get("identifier") or ""
        if not identifier:
            raise ValueError("identifier requerido")
        return await self.scraper.fetch(identifier)


__all__ = ["ScrapeSingleNetwork"]
