from __future__ import annotations
"""RunNLPExtractionUseCase

Procesa textos de reseñas/comentarios para obtener sentimiento (-1..1) y temas.
Normaliza sentimiento a 0..1 (utilizando la lógica de INLPService.normalize_sentiment).
"""
from application.use_cases.base_use_case import BaseUseCase
from domain.interfaces.nlp_service import INLPService


class RunNLPExtractionUseCase(BaseUseCase[dict, dict]):
    def __init__(self, nlp: INLPService):
        super().__init__()
        self.nlp = nlp

    async def execute(self, payload: dict) -> dict:
        texts = payload.get("texts") or []
        if not isinstance(texts, list):
            raise ValueError("texts debe ser lista")
        res = await self.nlp.sentiment_and_topics(texts)
        sentiment = res.get("sentiment", 0.0)
        topics = res.get("topics") or []
        return {
            "raw_sentiment": sentiment,
            "sentiment_norm": self.nlp.normalize_sentiment(sentiment),
            "topics": topics,
        }


__all__ = ["RunNLPExtractionUseCase"]
