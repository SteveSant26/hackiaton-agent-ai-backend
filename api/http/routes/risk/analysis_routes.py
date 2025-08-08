from fastapi import APIRouter, Depends, UploadFile, File

from application.llm.schemas import RiskAnalysisOutput
from infrastructure.dependencies.services.risk_analysis_service import (
    get_risk_analysis_service,
)
from application.llm.risk_analysis_service import RiskAnalysisService


analysis_router = APIRouter(prefix="/risk/analysis", tags=["Risk Analysis (LLM)"])


@analysis_router.post("/text", response_model=RiskAnalysisOutput)
def analyze_text(
    payload: dict,
    service: RiskAnalysisService = Depends(get_risk_analysis_service),
):
    text = payload.get("text", "")
    return service.analyze_text(text)


@analysis_router.post("/pdf", response_model=RiskAnalysisOutput)
def analyze_pdf(
    file: UploadFile = File(...),
    service: RiskAnalysisService = Depends(get_risk_analysis_service),
):
    import tempfile

    with tempfile.NamedTemporaryFile(delete=True, suffix=".pdf") as tmp:
        tmp.write(file.file.read())
        tmp.flush()
        return service.analyze_pdf(tmp.name)
