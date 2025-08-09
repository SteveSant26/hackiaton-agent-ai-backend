from typing import Any, Dict

from application.services.risk_scoring.dto_adapter import \
    structured_request_to_payload
from application.services.risk_scoring_service import RiskScoringService
from dtos.request.risk_scoring_structured import RiskScoringStructuredRequest

from .base_use_case import BaseUseCase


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


class ComputeStructuredRiskScoreUseCase(
    BaseUseCase[RiskScoringStructuredRequest, Dict[str, Any]]
):
    def __init__(self, service: RiskScoringService):
        super().__init__()
        self.service = service

    async def execute(self, data: RiskScoringStructuredRequest) -> Dict[str, Any]:
        payload = structured_request_to_payload(data)
        return self.service.compute(payload)
