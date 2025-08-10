import re

from application.services.risk_analysis_service.risk_analysis_service import (
    RiskAnalysisService,
)
from application.use_cases.base_use_case import BaseUseCase
from dtos.response.risk_analysis import RiskAnalysisResponse


class AnalyzeTextUseCase(BaseUseCase[str, RiskAnalysisResponse]):
    def __init__(self, service: RiskAnalysisService):
        super().__init__()
        self.service = service

    async def execute(self, text: str) -> RiskAnalysisResponse:
        txt = (text or "").strip()
        if not txt:
            return RiskAnalysisResponse.empty()
        return self.service.analyze_text(txt)

    def _extract_ruc(self, text: str) -> str | None:
        m = re.search(r"\b(\d{13})\b", text)
        return m.group(1) if m else None
