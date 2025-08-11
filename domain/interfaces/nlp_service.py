from __future__ import annotations
from abc import ABC, abstractmethod

class INLPService(ABC):
    @abstractmethod
    async def sentiment_and_topics(self, texts: list[str]) -> dict: ...
    def normalize_sentiment(self, raw: float) -> float:
        # suponemos rango -1..1 -> 0..1
        if raw is None:
            return 0.5
        return max(0.0, min(1.0, (raw + 1) / 2))
