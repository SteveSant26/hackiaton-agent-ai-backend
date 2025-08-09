from typing import Any, Dict

from .base_use_case import BaseUseCase
from application.services.risk_scoring_service import RiskScoringService


class ComputeRiskScoreUseCase(BaseUseCase[Dict[str, Any], Dict[str, Any]]):
    def __init__(self, service: RiskScoringService):
        super().__init__()
        self.service = service

    async def execute(self, data: Dict[str, Any]) -> Dict[str, Any]:
        return self.service.compute(data)


class SimulateRiskUseCase(BaseUseCase[Dict[str, Any], Dict[str, Any]]):
    def __init__(self, service: RiskScoringService):
        super().__init__()
        self.service = service

    async def execute(self, data: Dict[str, Any]) -> Dict[str, Any]:
        # Las simulaciones ya vienen incluidas en compute().
        return self.service.compute(data)
