from pydantic import BaseModel, Field
from typing import Literal, Optional, List

from domain.enums.risk_level import RiskLevel


NO_DATA: str = "Not available"  # Shared constant for missing data


class RawValues(BaseModel):
    sales: str = NO_DATA
    cash_flow: str = NO_DATA
    assets: str = NO_DATA
    liabilities: str = NO_DATA


class NormalizedNumbers(BaseModel):
    sales_usd: Optional[float] = None
    cash_flow_usd: Optional[float] = None
    assets_usd: Optional[float] = None
    liabilities_usd: Optional[float] = None


class DerivedRatios(BaseModel):
    debt_to_assets: Optional[float] = None
    cash_flow_margin: Optional[float] = None


class ExtractedData(BaseModel):
    raw_values: RawValues
    normalized_numbers: NormalizedNumbers
    derived_ratios: DerivedRatios


class RiskFactor(BaseModel):
    type: Literal["financiero", "operativo", "reputacional", "otro"]
    weight: float
    impact: Literal["positivo", "negativo"]
    reason: str
    inferred: bool = False


class Uncertainty(BaseModel):
    has_low_context: bool
    notes: str


class SourceEvidence(BaseModel):
    chunk_index: int
    evidence: str


class RiskAnalysisOutput(BaseModel):
    summary: str = Field(..., description="Document summary")
    key_data: dict = Field(
        ..., description="Basic financial data as strings (original surface form)"
    )
    extracted: ExtractedData
    risk: RiskLevel
    risk_score: int = Field(..., ge=0, le=100)
    justification: str
    factors: List[RiskFactor]
    missing_data: List[str]
    recommendations: List[str]
    uncertainty: Uncertainty
    sources: List[SourceEvidence]

    @classmethod
    def empty(cls) -> "RiskAnalysisOutput":
        return cls(
            summary=NO_DATA,
            key_data={
                "sales": NO_DATA,
                "cash_flow": NO_DATA,
                "assets": NO_DATA,
                "liabilities": NO_DATA,
            },
            extracted=ExtractedData(
                raw_values=RawValues(),
                normalized_numbers=NormalizedNumbers(),
                derived_ratios=DerivedRatios(),
            ),
            risk=RiskLevel.MEDIUM,
            risk_score=50,
            justification=NO_DATA,
            factors=[],
            missing_data=[],
            recommendations=[],
            uncertainty=Uncertainty(has_low_context=True, notes=NO_DATA),
            sources=[],
        )

    @classmethod
    def is_invalid(cls) -> "RiskAnalysisOutput":
        return cls(
            summary="Partial analysis or unexpected output format from the LLM",
            key_data={
                "sales": NO_DATA,
                "cash_flow": NO_DATA,
                "assets": NO_DATA,
                "liabilities": NO_DATA,
            },
            extracted=ExtractedData(
                raw_values=RawValues(),
                normalized_numbers=NormalizedNumbers(),
                derived_ratios=DerivedRatios(),
            ),
            risk=RiskLevel.MEDIUM,
            risk_score=50,
            justification="The model's response could not be fully validated.",
            factors=[],
            missing_data=[],
            recommendations=[],
            uncertainty=Uncertainty(has_low_context=True, notes="Validation error"),
            sources=[],
        )
