from fastapi import APIRouter, Depends, UploadFile, File

from dtos.response.risk_analysis_response import RiskAnalysisOutput
from infrastructure.dependencies.use_cases.risk_analysis_use_cases import (
    get_analyze_pdf_use_case,
    get_analyze_text_use_case,
    get_compute_ratios_from_llm_use_case,
)
from application.use_cases.risk_analysis.compute_ratios_from_llm_use_case import (
    ComputeRatiosFromLLMUseCase,
)
from application.use_cases.risk_analysis.analyze_pdf_use_case import AnalyzePDFUseCase
from application.use_cases.risk_analysis.analyze_text_use_case import AnalyzeTextUseCase
import tempfile


analysis_router = APIRouter(prefix="/risk/analysis", tags=["Risk Analysis (LLM)"])


@analysis_router.post("/text", response_model=RiskAnalysisOutput)
async def analyze_text(
    payload: dict,
    use_case: AnalyzeTextUseCase = Depends(get_analyze_text_use_case),
):
    text = payload.get("text", "")
    return await use_case.execute(text)


@analysis_router.post("/pdf", response_model=RiskAnalysisOutput)
async def analyze_pdf(
    file: UploadFile = File(...),
    use_case: AnalyzePDFUseCase = Depends(get_analyze_pdf_use_case),
):
    # Leer bytes directamente y delegar al caso de uso que utiliza IPDFHandler
    pdf_bytes = file.file.read()
    return await use_case.execute(pdf_bytes)


@analysis_router.post("/pdf+ratios")
async def analyze_pdf_with_ratios(
    file: UploadFile = File(...),
    analyze_use_case: AnalyzePDFUseCase = Depends(get_analyze_pdf_use_case),
    ratios_use_case: ComputeRatiosFromLLMUseCase = Depends(
        get_compute_ratios_from_llm_use_case
    ),
):
    """Analiza PDF con LLM y computa ratios financieros básicos si es posible."""
    pdf_bytes = file.file.read()
    analysis = await analyze_use_case.execute(pdf_bytes)
    ratios = await ratios_use_case.execute(analysis)
    return {"analysis": analysis, "ratios": ratios}
