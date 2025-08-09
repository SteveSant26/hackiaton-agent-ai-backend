from fastapi import APIRouter, Depends, File, UploadFile

from application.use_cases.risk_analysis.analyze_pdf_use_case import \
    AnalyzePDFUseCase
from application.use_cases.risk_analysis.analyze_text_use_case import \
    AnalyzeTextUseCase
from dtos.response.risk_analysis import RiskAnalysisResponse
from infrastructure.dependencies.use_cases.risk_analysis_use_cases import (
    get_analyze_pdf_use_case, get_analyze_text_use_case)

analysis_router = APIRouter(prefix="/risk/analysis", tags=["Risk Analysis (LLM)"])


@analysis_router.post("/text", response_model=RiskAnalysisResponse)
async def analyze_text(
    payload: dict,
    use_case: AnalyzeTextUseCase = Depends(get_analyze_text_use_case),
):
    print(f"Received payload: {payload}")
    text = payload.get("text", "")
    return await use_case.execute(text)


@analysis_router.post("/pdf", response_model=RiskAnalysisResponse)
async def analyze_pdf(
    file: UploadFile = File(...),
    use_case: AnalyzePDFUseCase = Depends(get_analyze_pdf_use_case),
):
    # Leer bytes directamente y delegar al caso de uso que utiliza IPDFHandler
    pdf_bytes = file.file.read()
    return await use_case.execute(pdf_bytes)
