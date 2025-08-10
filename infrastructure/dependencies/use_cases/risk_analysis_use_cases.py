from fastapi import Depends

from application.services.risk_analysis_service.risk_analysis_service import \
    RiskAnalysisService
from application.use_cases.risk_analysis.analyze_pdf_use_case import \
    AnalyzePDFUseCase
from application.use_cases.risk_analysis.analyze_text_use_case import \
    AnalyzeTextUseCase
from domain.interfaces.file_handler import IFileHandler
from infrastructure.dependencies.services import get_risk_analysis_service
from infrastructure.handlers.file_handlers.pdf_handler import PDFHandler


def get_pdf_handler() -> IFileHandler:
    return PDFHandler()


def get_analyze_text_use_case(
    service: RiskAnalysisService = Depends(get_risk_analysis_service),
) -> AnalyzeTextUseCase:
    return AnalyzeTextUseCase(service=service)


def get_analyze_pdf_use_case(
    service: RiskAnalysisService = Depends(get_risk_analysis_service),
    pdf_handler: IFileHandler = Depends(get_pdf_handler),
) -> AnalyzePDFUseCase:
    return AnalyzePDFUseCase(service=service, pdf_handler=pdf_handler)


__all__ = ["get_analyze_text_use_case", "get_analyze_pdf_use_case", "get_pdf_handler"]
