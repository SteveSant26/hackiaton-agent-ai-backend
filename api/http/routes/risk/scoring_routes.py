from fastapi import APIRouter, Depends

from infrastructure.dependencies.use_cases.risk_use_cases import (
    get_compute_risk_use_case,
    get_simulate_risk_use_case,
)
from application.use_cases.risk_scoring_use_cases import (
    ComputeRiskScoreUseCase,
    SimulateRiskUseCase,
)
from dtos.request.risk_scoring_structured import RiskScoringStructuredRequest

scoring_router = APIRouter(prefix="/risk/scoring", tags=["Risk Scoring (Structured)"])


@scoring_router.post("/compute")
async def compute_score(
    req: RiskScoringStructuredRequest,
    use_case: ComputeRiskScoreUseCase = Depends(get_compute_risk_use_case),
):
    return await use_case.execute(req.to_payload())


@scoring_router.post("/simulate")
async def simulate_score(
    req: RiskScoringStructuredRequest,
    use_case: SimulateRiskUseCase = Depends(get_simulate_risk_use_case),
):
    return await use_case.execute(req.to_payload())
