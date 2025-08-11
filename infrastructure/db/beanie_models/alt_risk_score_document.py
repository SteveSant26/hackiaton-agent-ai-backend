from __future__ import annotations
from beanie import Indexed
from pydantic import Field
from .time_stamp_mixin import TimeStampMixin

class AltRiskScoreDocument(TimeStampMixin):
    tax_id: str = Indexed()
    application_id: str = Indexed()
    score: float
    risk_class: str
    recommended_credit_limit: float
    dimension_breakdown: dict = Field(default_factory=dict)
    driver_contributions: list[dict] = Field(default_factory=list)
    missing_variables: list[str] = Field(default_factory=list)

    class Settings:
        name = "alt_scores"
