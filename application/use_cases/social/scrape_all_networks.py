from __future__ import annotations

from typing import Any, Dict, List

from application.use_cases.base_use_case import BaseUseCase
from domain.entities.social_footprint import SocialFootprint
from domain.interfaces.social_scraper_port import SocialScraperPort


class ScrapeAllNetworks(BaseUseCase[Dict[str, Any], List[SocialFootprint]]):
    """Caso de uso: obtener footprints de múltiples redes.

    Input: {
      "identifiers": { "facebook": str | None, "instagram": str | None, ... }
    }
    Output: List[SocialFootprint]
    """

    def __init__(self, scrapers: Dict[str, SocialScraperPort]):
        super().__init__()
        self.scrapers = scrapers

    async def execute(self, params: Dict[str, Any]) -> List[SocialFootprint]:
        raw = params.get("identifiers", {}) if params else {}
        identifiers: Dict[str, str] = raw if isinstance(raw, dict) else {}
        results: List[SocialFootprint] = []
        for platform, scraper in self.scrapers.items():
            identifier = identifiers.get(platform)
            if not identifier:
                continue
            try:
                results.append(await scraper.fetch(identifier))
            except Exception as e:  # homogéneo: construir footprint con error
                results.append(
                    SocialFootprint(
                        platform=platform,
                        identifier=identifier,
                        ok=False,
                        error=str(getattr(e, "identifier", None) or "upstream_error"),
                        data={},
                    )
                )
        return results


__all__ = ["ScrapeAllNetworks"]
