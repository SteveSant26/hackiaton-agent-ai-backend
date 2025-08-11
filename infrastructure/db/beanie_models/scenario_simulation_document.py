from __future__ import annotations
from beanie import Indexed
from pydantic import Field
from .time_stamp_mixin import TimeStampMixin

class ScenarioSimulationDocument(TimeStampMixin):
    tax_id: str = Indexed()
    application_id: str = Indexed()
    name: str
    deltas: dict = Field(default_factory=dict)
    new_score: float
    new_risk_class: str
    score_delta: float
    recommended_credit_limit: float

    class Settings:
        name = "scenario_simulations"
