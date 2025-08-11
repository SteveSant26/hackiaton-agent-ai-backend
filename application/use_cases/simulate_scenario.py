from __future__ import annotations
from application.use_cases.base_use_case import BaseUseCase
from domain.interfaces.scoring_service import IScoringService

class SimulateScenarioUseCase(BaseUseCase[dict, dict]):
    def __init__(self, scoring: IScoringService):
        super().__init__()
        self.scoring = scoring
    async def execute(self, base_feature_vector: dict, deltas: dict) -> dict:
        scenario_vector = dict(base_feature_vector)
        for k, v in deltas.items():
            if k in scenario_vector and isinstance(v, (int, float)):
                new_val = scenario_vector[k] + v
                if new_val < 0:
                    new_val = 0.0
                if new_val > 1:
                    new_val = 1.0
                scenario_vector[k] = new_val
        result = self.scoring.score(scenario_vector)
        base = self.scoring.score(base_feature_vector)
        result["score_delta"] = result["score"] - base["score"]
        return result
