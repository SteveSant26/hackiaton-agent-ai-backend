from __future__ import annotations
from typing import List, Optional
from pydantic import BaseModel, Field
from domain.enums import CreditApplicationStatus

class CreditApplicationCreateRequest(BaseModel):
    tax_id: str
    social_handle: Optional[str] = None
    references: List[dict] = Field(default_factory=list)

class CreditApplicationCreateResponse(BaseModel):
    application_id: str
    status: CreditApplicationStatus

class SimulationRequest(BaseModel):
    deltas: dict[str, float]

class SimulationResponse(BaseModel):
    new_score: float
    new_risk_class: str
    score_delta: float
    recommended_credit_limit: float
