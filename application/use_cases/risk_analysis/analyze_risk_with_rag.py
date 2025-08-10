from __future__ import annotations

from application.use_cases.base_use_case import BaseUseCase
from domain.interfaces.retriever import IRetriever
from domain.interfaces.risk_analyzer import IRiskAnalyzer
from dtos.request.risk.risk_analysis_rag import RiskAnalysisRAGRequest
from dtos.response.risk_analysis import RiskAnalysisResponse


class AnalyzeRiskWithRAGUseCase(
    BaseUseCase[RiskAnalysisRAGRequest, RiskAnalysisResponse]
):
    """Use case que desacopla retrieval del análisis de riesgo."""

    def __init__(self, analyzer: IRiskAnalyzer, retriever: IRetriever):
        super().__init__()
        self.analyzer = analyzer
        self.retriever = retriever

    async def execute(self, req: RiskAnalysisRAGRequest) -> RiskAnalysisResponse:
        text = (req.text or "").strip()
        if not text:
            return RiskAnalysisResponse.empty()
        query = text[:250]
        context = ""
        if req.ruc:
            context = self.retriever.build_company_context(req.ruc, query, k=5)
        if not context:
            context = self.retriever.build_context(query, k=5)
        if hasattr(self.analyzer, "analyze_text_with_context"):
            return getattr(self.analyzer, "analyze_text_with_context")(text, context)
        # fallback a versión interna
        return self.analyzer.analyze_text_with_context(text, context)
