from fastapi import APIRouter, Depends

from application.use_cases.risk_scoring_use_cases import (
    ComputeRiskScoreUseCase,
    SimulateRiskUseCase,
)
from dtos.request.risk_scoring_request import (
    RiskScoringRequestDTO,
    RiskSimulationRequestDTO,
)
from dtos.response.risk_scoring_response import (
    RiskScoringResponseDTO,
    RiskSimulationResponseDTO,
)
from infrastructure.dependencies.use_cases.risk_use_cases import (
    get_compute_risk_use_case,
    get_simulate_risk_use_case,
)

risk_router = APIRouter(prefix="/risk", tags=["Risk Scoring"])


@risk_router.post("/score", response_model=RiskScoringResponseDTO)
async def compute_score(
    req: RiskScoringRequestDTO,
    use_case: ComputeRiskScoreUseCase = Depends(get_compute_risk_use_case),
):
    return use_case.execute(req)


@risk_router.post("/simulate", response_model=RiskSimulationResponseDTO)
async def simulate(
    req: RiskSimulationRequestDTO,
    use_case: SimulateRiskUseCase = Depends(get_simulate_risk_use_case),
):
    return use_case.execute(req)
