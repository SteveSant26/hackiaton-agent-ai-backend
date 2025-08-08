from typing import Optional

from pydantic import BaseModel, Field, field_validator


class RiskScoringRequestDTO(BaseModel):
    """Datos de entrada para calcular el riesgo financiero de una PYME."""

    company_name: str = Field(..., description="Nombre de la empresa")
    sector: Optional[str] = Field(None, description="Sector económico")
    years_in_business: Optional[int] = Field(
        None, ge=0, description="Años de operación"
    )

    monthly_revenue: float = Field(..., ge=0, description="Ingresos mensuales")
    monthly_expenses: float = Field(..., ge=0, description="Gastos mensuales")
    cash_on_hand: float = Field(..., ge=0, description="Caja disponible")
    assets: float = Field(..., ge=0, description="Activos")
    liabilities: float = Field(..., ge=0, description="Pasivos")

    # Señales alternativas (0 a 1)
    digital_presence_score: Optional[float] = Field(
        None, ge=0, le=1, description="Presencia digital normalizada (0-1)"
    )
    social_sentiment_score: Optional[float] = Field(
        None, ge=0, le=1, description="Sentimiento social normalizado (0-1)"
    )
    supplier_refs_score: Optional[float] = Field(
        None, ge=0, le=1, description="Referencias comerciales normalizadas (0-1)"
    )
    payment_history_score: Optional[float] = Field(
        None, ge=0, le=1, description="Historial de pagos normalizado (0-1)"
    )
    reviews_count: Optional[int] = Field(
        None, ge=0, description="Cantidad de reseñas/referencias"
    )
    location: Optional[str] = Field(None, description="Ubicación geográfica")

    @field_validator("monthly_revenue")
    @classmethod
    def validate_revenue(cls, v: float) -> float:
        if v <= 0:
            # Evitar divisiones por cero; requerimos ingresos > 0 para métricas relativas
            raise ValueError("monthly_revenue debe ser > 0")
        return v


class RiskSimulationRequestDTO(RiskScoringRequestDTO):
    """Simulación a partir del request base con variaciones propuestas."""

    delta_revenue_pct: float = Field(
        0,
        description="Variación porcentual de ingresos, ej. 0.1 = +10%",
    )
    delta_expenses_pct: float = Field(
        0,
        description="Variación porcentual de gastos, ej. -0.05 = -5%",
    )
    delta_sentiment: float = Field(
        0,
        description="Ajuste al sentimiento social en escala absoluta (0-1)",
    )
