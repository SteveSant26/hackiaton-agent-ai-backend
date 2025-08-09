from typing import Any, Dict

from .base_use_case import BaseUseCase
from application.services.risk_scoring_service import RiskScoringService


class ComputeRiskScoreUseCase(BaseUseCase[Dict[str, Any], Dict[str, Any]]):
    def __init__(self, service: RiskScoringService):
        super().__init__()
        self.service = service

    async def execute(self, data: Dict[str, Any]) -> Dict[str, Any]:
        # Prefer enriched async path if available
        if hasattr(self.service, "compute_with_enrichment"):
            return await self.service.compute_with_enrichment(data)  # type: ignore[attr-defined]
        return self.service.compute(data)


class SimulateRiskUseCase(BaseUseCase[Dict[str, Any], Dict[str, Any]]):
    def __init__(self, service: RiskScoringService):
        super().__init__()
        self.service = service

    async def execute(self, data: Dict[str, Any]) -> Dict[str, Any]:
        # Simulations delivered in compute output currently.
        if hasattr(self.service, "compute_with_enrichment"):
            return await self.service.compute_with_enrichment(data)  # type: ignore[attr-defined]
        return self.service.compute(data)
