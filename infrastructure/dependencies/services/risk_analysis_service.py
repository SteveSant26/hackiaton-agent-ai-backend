from application.services.risk_analysis_service.risk_analysis_service import (
    RiskAnalysisService,
)


def get_risk_analysis_service() -> RiskAnalysisService:
    return RiskAnalysisService()
