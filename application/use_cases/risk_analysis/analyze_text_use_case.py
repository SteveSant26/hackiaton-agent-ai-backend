from application.use_cases.base_use_case import BaseUseCase
from dtos.response.risk_analysis import RiskAnalysisResponse
from application.llm.risk_analysis_service import RiskAnalysisService


class AnalyzeTextUseCase(BaseUseCase[str, RiskAnalysisResponse]):
    def __init__(self, service: RiskAnalysisService):
        super().__init__()
        self.service = service

    async def execute(self, text: str) -> RiskAnalysisResponse:
        # Usar versión con retrieval si está disponible
        if hasattr(self.service, "analyze_text_with_retrieval"):
            return self.service.analyze_text_with_retrieval(text or "")
        return self.service.analyze_text(text or "")
