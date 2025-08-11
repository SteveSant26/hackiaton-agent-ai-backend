from __future__ import annotations
"""RunSocialScrapingUseCase

Obtiene un snapshot social (una red para MVP) sin fallar si faltan datos.
"""
from application.use_cases.base_use_case import BaseUseCase
from domain.interfaces.social_scraper import ISocialScraper, SocialSnapshot


class RunSocialScrapingUseCase(BaseUseCase[str, SocialSnapshot]):
    def __init__(self, scraper: ISocialScraper):
        super().__init__()
        self.scraper = scraper

    async def execute(self, handle: str) -> SocialSnapshot:
        if not handle:
            raise ValueError("handle requerido")
        snapshot = await self.scraper.fetch(handle)
        # ensure expected keys with defaults
        for k, default in {
            "follower_count": 0,
            "post_frequency_norm": 0.0,
            "review_count_norm": 0.0,
            "review_texts": [],
        }.items():
            snapshot.setdefault(k, default)
        return snapshot


__all__ = ["RunSocialScrapingUseCase"]
