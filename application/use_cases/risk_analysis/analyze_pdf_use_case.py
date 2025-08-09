from application.use_cases.base_use_case import BaseUseCase
from dtos.response.risk_analysis import RiskAnalysisResponse
from application.llm.risk_analysis_service import RiskAnalysisService
from domain.interfaces import IPDFHandler


class AnalyzePDFUseCase(BaseUseCase[bytes, RiskAnalysisResponse]):
    """Caso de uso: analiza un PDF (bytes) extrayendo texto y aplicando el servicio LLM."""

    def __init__(self, service: RiskAnalysisService, pdf_handler: IPDFHandler):
        super().__init__()
        self.service = service
        self.pdf_handler = pdf_handler

    async def execute(self, pdf_bytes: bytes) -> RiskAnalysisResponse:
        if not pdf_bytes:
            return RiskAnalysisResponse.empty()
        text = self.pdf_handler.pdf_to_text(pdf_bytes)
        if hasattr(self.service, "analyze_text_with_retrieval"):
            return self.service.analyze_text_with_retrieval(text)
        return self.service.analyze_text(text)
