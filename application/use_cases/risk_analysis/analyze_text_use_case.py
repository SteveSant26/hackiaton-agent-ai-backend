from application.use_cases.base_use_case import BaseUseCase
from dtos.response.risk_analysis_response import RiskAnalysisOutput
from application.llm.risk_analysis_service import RiskAnalysisService


class AnalyzeTextUseCase(BaseUseCase[str, RiskAnalysisOutput]):
    def __init__(self, service: RiskAnalysisService):
        super().__init__()
        self.service = service

    async def execute(self, text: str) -> RiskAnalysisOutput:
        return self.service.analyze_text(text or "")
