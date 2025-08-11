from __future__ import annotations

from datetime import datetime
from typing import Dict

from pydantic import BaseModel, Field


class ScenarioSimulationEntity(BaseModel):
    id: str
    tax_id: str
    application_id: str
    name: str
    created_at: datetime = Field(default_factory=datetime.utcnow)
    deltas: Dict[str, float] = Field(default_factory=dict)  # feature -> delta applied
    new_score: float
    new_risk_class: str
    score_delta: float
    recommended_credit_limit: float
