from pydantic import BaseModel, Field
from typing import List, Dict
from domain.enums import RiskLevel, RiskFactorImpact, RiskFactorType
from .constants import NO_DATA
from .extracted_data import ExtractedData
from .risk_factor import RiskFactor
from .uncertainty import Uncertainty
from .source_evidence import SourceEvidence
from .raw_values import RawValues
from .normalized_numbers import NormalizedNumbers
from .derived_ratios import DerivedRatios


class RiskAnalysisResponse(BaseModel):
    summary: str = Field(..., description="Document summary")
    key_data: Dict[str, str] = Field(..., description="Basic financial data as strings")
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
    def empty(cls) -> "RiskAnalysisResponse":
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
    def is_invalid(cls) -> "RiskAnalysisResponse":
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
