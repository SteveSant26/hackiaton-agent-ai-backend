from __future__ import annotations


from dataclasses import dataclass
from datetime import datetime
from typing import Any, Dict, Optional

from motor.motor_asyncio import AsyncIOMotorDatabase
from domain.interfaces.risk_weights_repository import IRiskWeightsRepository

_COLLECTION = "risk_weights"


@dataclass
class RiskWeightsConfig:
    id: Any
    name: str
    weights: Dict[str, float]
    created_at: datetime | None = None
    updated_at: datetime | None = None

    def apply(self) -> Dict[str, float]:
        # Caller (RiskScoringService) will validate keys; we ensure sum≈1.0
        total = sum(self.weights.values())
        if not (0.999 <= total <= 1.001):  # basic tolerance
            # Normalize proportionally instead of raising to keep service resilient
            if total > 0:
                factor = 1.0 / total
                self.weights = {
                    k: round(v * factor, 6) for k, v in self.weights.items()
                }
        return self.weights


class MongoRiskWeightsRepository(IRiskWeightsRepository):
    def __init__(self, db: AsyncIOMotorDatabase):
        self._col = db[_COLLECTION]

    async def get_active(self) -> Optional[RiskWeightsConfig]:
        doc = await self._col.find_one(
            {"active": True}, sort=[("updated_at", -1), ("created_at", -1)]
        )
        if not doc:
            return None
        weights = doc.get("weights") or {}
        # Defensive: cast to float
        safe_weights: Dict[str, float] = {}
        for k, v in weights.items():
            try:
                safe_weights[k] = float(v)
            except Exception:
                continue
        return RiskWeightsConfig(
            id=doc.get("_id"),
            name=doc.get("name", "unknown"),
            weights=safe_weights,
            created_at=doc.get("created_at"),
            updated_at=doc.get("updated_at"),
        )


__all__ = ["MongoRiskWeightsRepository", "RiskWeightsConfig"]
