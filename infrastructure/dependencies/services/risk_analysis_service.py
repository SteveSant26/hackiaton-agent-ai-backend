from application.services.risk_analysis_service.risk_analysis_service import (
    RiskAnalysisService,
)
from infrastructure.dependencies.llm import get_llm_factory


def get_risk_analysis_service() -> RiskAnalysisService:
    return RiskAnalysisService(llm_factory=get_llm_factory())
