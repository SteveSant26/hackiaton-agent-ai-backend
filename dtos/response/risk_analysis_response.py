from pydantic import BaseModel, Field
from typing import Literal

from domain.enums.risk_level import RiskLevel


class RiskAnalysisOutput(BaseModel):
    summary: str = Field(..., description="Document summary")
    key_data: dict = Field(
        ...,
        description="Normalized financial data: sales, cash_flow, assets, liabilities",
    )
    risk: RiskLevel
    justification: str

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
            risk=RiskLevel.MEDIUM,
            justification=NO_DATA,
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
            risk=RiskLevel.MEDIUM,
            justification="The model's response could not be fully validated.",
        )


# Shared constant for missing data
NO_DATA: str = "Not available"
