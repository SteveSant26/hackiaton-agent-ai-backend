from pydantic import BaseModel
from typing import Literal
from domain.enums import RiskLevel, RiskFactorImpact, RiskFactorType


class RiskFactor(BaseModel):
    type: RiskFactorType
    weight: float
    impact: RiskFactorImpact
    reason: str
    inferred: bool = False
