from __future__ import annotations
from domain.interfaces.social_scraper import ISocialScraper, SocialSnapshot
from domain.interfaces.nlp_service import INLPService
import random

class DummySocialScraper(ISocialScraper):
    async def fetch(self, handle: str) -> SocialSnapshot:  # pragma: no cover
        return SocialSnapshot(
            follower_count=150,
            post_frequency_norm=0.6,
            review_count_norm=0.5,
            review_texts=["Buen servicio", "Entrega rápida"],
        )

class DummyNLPService(INLPService):
    async def sentiment_and_topics(self, texts):  # pragma: no cover
        if not texts:
            return {"sentiment": 0.0, "topics": []}
        return {"sentiment": random.uniform(-0.1, 0.3), "topics": ["servicio", "entrega"]}

def get_social_scraper() -> ISocialScraper:
    return DummySocialScraper()

def get_nlp_service() -> INLPService:
    return DummyNLPService()

__all__ = ["get_social_scraper", "get_nlp_service"]
