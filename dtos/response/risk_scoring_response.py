from typing import Optional

from pydantic import BaseModel, Field


class RiskScoringResponseDTO(BaseModel):
    score: float = Field(..., ge=0, le=1, description="Score normalizado (0-1)")
    risk_level: str = Field(..., description="Nivel de riesgo: low | medium | high")
    recommended_credit_limit: float = Field(
        ..., ge=0, description="Límite de crédito recomendado"
    )
    rationale: str = Field(..., description="Resumen explicativo del score")


class RiskSimulationResponseDTO(RiskScoringResponseDTO):
    delta_score: Optional[float] = Field(
        None, description="Diferencia de score respecto al caso base"
    )
    notes: Optional[str] = None
