from application.use_cases.base_use_case import BaseUseCase
from dtos.response.risk_analysis import RiskAnalysisResponse
from application.services.risk_analysis_service.risk_analysis_service import (
    RiskAnalysisService,
)
from domain.interfaces import IPDFHandler
from domain.interfaces.retriever import IRetriever
import re


class AnalyzePDFUseCase(BaseUseCase[bytes, RiskAnalysisResponse]):
    """Caso de uso: analiza un PDF (bytes) extrayendo texto y aplicando el servicio LLM."""

    def __init__(
        self,
        service: RiskAnalysisService,
        pdf_handler: IPDFHandler,
        retriever: IRetriever | None = None,
    ):
        super().__init__()
        self.service = service
        self.pdf_handler = pdf_handler
        self.retriever = retriever

    async def execute(self, pdf_bytes: bytes) -> RiskAnalysisResponse:
        if not pdf_bytes:
            return RiskAnalysisResponse.empty()
        text = self.pdf_handler.pdf_to_text(pdf_bytes)
        txt = (text or "").strip()
        if not txt:
            return RiskAnalysisResponse.empty()
        if self.retriever and hasattr(self.service, "analyze_text_with_context"):
            ruc = self._extract_ruc(txt)
            query = txt[:250]
            context = ""
            if ruc:
                context = self.retriever.build_company_context(ruc, query, k=5)
            if not context:
                context = self.retriever.build_context(query, k=5)
            return self.service.analyze_text_with_context(txt, context)
        return self.service.analyze_text(txt)

    def _extract_ruc(self, text: str) -> str | None:
        m = re.search(r"\b(\d{13})\b", text)
        return m.group(1) if m else None
