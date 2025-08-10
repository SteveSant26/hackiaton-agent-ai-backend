from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field, field_validator


class CompanyInfo(BaseModel):
    tax_id: str = Field(..., min_length=10, max_length=20)
    business_name: Optional[str] = None


class FinancialData(BaseModel):
    cash_flow_avg: float
    debt_ratio: float
    income_variability: float


class DigitalReputation(BaseModel):
    reviews_score: float
    social_activity_score: float


class CommercialReferences(BaseModel):
    supplier_history_score: float
    customer_recommendations_score: float


class HistoricalBehavior(BaseModel):
    payment_compliance_score: float
    on_time_delivery_score: float


class SimulationInputs(BaseModel):
    scenario_income_plus_10: float
    scenario_reputation_improved: float


class RiskScoringStructuredRequest(BaseModel):
    company: CompanyInfo
    financial_data: FinancialData
    digital_reputation: DigitalReputation
    commercial_references: CommercialReferences
    historical_behavior: HistoricalBehavior
    simulations: SimulationInputs

    @field_validator(
        "company",
        "financial_data",
        "digital_reputation",
        "commercial_references",
        "historical_behavior",
        "simulations",
        mode="before",
    )
    @classmethod
    def _passthrough(cls, v):  # placeholder for future normalization
        return v

    def to_payload(self) -> dict:
        d = self.model_dump()
        return d
