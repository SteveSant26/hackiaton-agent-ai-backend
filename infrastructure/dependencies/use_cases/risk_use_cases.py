from application.services.risk_scoring_service import RiskScoringService
from application.use_cases.risk_scoring_use_cases import (
    ComputeRiskScoreUseCase,
    SimulateRiskUseCase,
)


def get_scoring_service() -> RiskScoringService:
    return RiskScoringService()


def get_compute_risk_use_case() -> ComputeRiskScoreUseCase:
    return ComputeRiskScoreUseCase(service=get_scoring_service())


def get_simulate_risk_use_case() -> SimulateRiskUseCase:
    return SimulateRiskUseCase(service=get_scoring_service())
