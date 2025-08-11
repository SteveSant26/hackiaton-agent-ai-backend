from __future__ import annotations
"""BuildFeatureVectorUseCase

Une módulo de ingeniería de características + imputación marcando faltantes.
"""
from application.use_cases.base_use_case import BaseUseCase
from domain.interfaces.feature_engineering_service import IFeatureEngineeringService


class BuildFeatureVectorUseCase(BaseUseCase[dict, dict]):
    def __init__(self, fe: IFeatureEngineeringService):
        super().__init__()
        self.fe = fe

    async def execute(self, payload: dict) -> dict:
        financials = payload.get("financials")
        reputation = payload.get("reputation")
        references = payload.get("references")
        behavior = payload.get("behavior")
        vec = self.fe.build_feature_vector(
            financials=financials, reputation=reputation, references=references, behavior=behavior
        )
        vec.setdefault("scenario_income_plus_10", vec.get("cash_flow_stability", 0.5))
        vec.setdefault("scenario_reputation_improved", vec.get("reputation_score", 0.5))
        filled, missing = self.fe.apply_imputation(vec)
        return {"raw": vec, "filled": filled, "missing": missing}


__all__ = ["BuildFeatureVectorUseCase"]
