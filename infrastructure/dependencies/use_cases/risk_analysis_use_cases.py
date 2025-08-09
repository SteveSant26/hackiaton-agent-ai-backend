from fastapi import Depends

from application.services.risk_analysis_service.risk_analysis_service import (
    RiskAnalysisService,
)
from application.use_cases.risk_analysis.analyze_pdf_use_case import AnalyzePDFUseCase
from application.use_cases.risk_analysis.analyze_text_use_case import AnalyzeTextUseCase
from domain.interfaces import IPDFHandler
from infrastructure.handlers.pdf_handler import PDFHandler
from infrastructure.dependencies.services import (
    get_risk_analysis_service,
    get_rag_retriever
)
from domain.interfaces.retriever import IRetriever


def get_pdf_handler() -> IPDFHandler:
    return PDFHandler()


def get_analyze_text_use_case(
    service: RiskAnalysisService = Depends(get_risk_analysis_service),
    retriever: IRetriever = Depends(get_rag_retriever),
) -> AnalyzeTextUseCase:
    return AnalyzeTextUseCase(service=service, retriever=retriever)


def get_analyze_pdf_use_case(
    service: RiskAnalysisService = Depends(get_risk_analysis_service),
    pdf_handler: IPDFHandler = Depends(get_pdf_handler),
    retriever: IRetriever = Depends(get_rag_retriever),
) -> AnalyzePDFUseCase:
    return AnalyzePDFUseCase(
        service=service, pdf_handler=pdf_handler, retriever=retriever
    )


__all__ = ["get_analyze_text_use_case", "get_analyze_pdf_use_case", "get_pdf_handler"]
