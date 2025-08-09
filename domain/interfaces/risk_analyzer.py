from __future__ import annotations
from abc import ABC, abstractmethod
from dtos.response.risk_analysis import RiskAnalysisResponse


class IRiskAnalyzer(ABC):
    """Contrato para servicios de análisis de riesgo asistidos por LLM."""

    @abstractmethod
    def analyze_text(self, document_text: str) -> RiskAnalysisResponse:  # pragma: no cover
        raise NotImplementedError

    @abstractmethod
    def analyze_text_with_retrieval(self, document_text: str) -> RiskAnalysisResponse:  # pragma: no cover
        raise NotImplementedError
