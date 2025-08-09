from fastapi import Depends

from application.llm.risk_analysis_service import RiskAnalysisService
from application.use_cases.risk_analysis.analyze_pdf_use_case import AnalyzePDFUseCase
from application.use_cases.risk_analysis.analyze_text_use_case import AnalyzeTextUseCase
from application.use_cases.risk_analysis.compute_ratios_from_llm_use_case import (
    ComputeRatiosFromLLMUseCase,
)
from domain.interfaces import IPDFHandler, IFinancialRatioCalculator
from infrastructure.handlers.pdf_handler import PDFHandler
from infrastructure.dependencies.handlers.financial_ratio_calculator import (
    get_financial_ratio_calculator,
)
from infrastructure.dependencies.services.risk_analysis_service import (
    get_risk_analysis_service,
)


def get_pdf_handler() -> IPDFHandler:
    return PDFHandler()


def get_analyze_text_use_case(
    service: RiskAnalysisService = Depends(get_risk_analysis_service),
) -> AnalyzeTextUseCase:
    return AnalyzeTextUseCase(service=service)


def get_analyze_pdf_use_case(
    service: RiskAnalysisService = Depends(get_risk_analysis_service),
    pdf_handler: IPDFHandler = Depends(get_pdf_handler),
) -> AnalyzePDFUseCase:
    return AnalyzePDFUseCase(service=service, pdf_handler=pdf_handler)


def get_compute_ratios_from_llm_use_case(
    calculator: IFinancialRatioCalculator = Depends(get_financial_ratio_calculator),
) -> ComputeRatiosFromLLMUseCase:
    return ComputeRatiosFromLLMUseCase(ratio_calculator=calculator)


__all__ = [
    "get_analyze_text_use_case",
    "get_analyze_pdf_use_case",
    "get_pdf_handler",
    "get_compute_ratios_from_llm_use_case",
]
