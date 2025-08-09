from __future__ import annotations

import datetime
from typing import Dict

from pydantic import BaseModel, Field, field_validator


class RiskWeightsConfig(BaseModel):
    id: str = Field(default="default", description="Identifier of the weight set")
    version: int = Field(default=1, ge=1)
    updated_at: datetime.datetime = Field(
        default_factory=lambda: datetime.datetime.now(datetime.timezone.utc)
    )
    weights: Dict[str, float]

    @field_validator("weights")
    @classmethod
    def validate_sum(cls, v: Dict[str, float]):
        total = sum(v.values())
        if abs(total - 1.0) > 1e-6:
            raise ValueError(f"La suma de los pesos debe ser 1.0 (actual={total})")
        return v

    def apply(self) -> Dict[str, float]:
        return self.weights.copy()
