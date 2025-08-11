from __future__ import annotations
from abc import ABC, abstractmethod

class IScoringService(ABC):
    @abstractmethod
    def score(self, feature_vector: dict) -> dict:  # pragma: no cover
        """Return dict with keys: score, risk_class, dimension_breakdown, drivers, recommended_credit_limit"""
        raise NotImplementedError
