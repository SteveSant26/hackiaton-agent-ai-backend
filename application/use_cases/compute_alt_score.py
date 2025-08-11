from __future__ import annotations
from application.use_cases.base_use_case import BaseUseCase
from domain.interfaces.scoring_service import IScoringService

class ComputeAltScoreUseCase(BaseUseCase[dict, dict]):
    def __init__(self, scoring: IScoringService):
        super().__init__()
        self.scoring = scoring
    async def execute(self, feature_vector: dict) -> dict:
        return self.scoring.score(feature_vector)
