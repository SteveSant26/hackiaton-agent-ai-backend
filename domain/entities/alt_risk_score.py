from __future__ import annotations

from datetime import datetime
from typing import Dict, List

from pydantic import BaseModel, Field


class DriverContribution(BaseModel):
    name: str
    contribution: float  # signed value


class AltRiskScoreEntity(BaseModel):
    id: str
    tax_id: str
    application_id: str
    created_at: datetime = Field(default_factory=datetime.utcnow)
    score: float
    risk_class: str
    recommended_credit_limit: float
    dimension_breakdown: Dict[str, float] = Field(default_factory=dict)
    driver_contributions: List[DriverContribution] = Field(default_factory=list)
    missing_variables: List[str] = Field(default_factory=list)
