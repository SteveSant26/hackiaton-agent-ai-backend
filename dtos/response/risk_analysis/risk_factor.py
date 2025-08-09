
from pydantic import BaseModel

from domain.enums import RiskFactorImpact, RiskFactorType


class RiskFactor(BaseModel):
    type: RiskFactorType
    weight: float
    impact: RiskFactorImpact
    reason: str
    inferred: bool = False
