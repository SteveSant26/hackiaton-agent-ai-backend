import re

from application.services.risk_analysis_service.risk_analysis_service import (
    RiskAnalysisService,
)
from application.use_cases.base_use_case import BaseUseCase
from domain.interfaces.file_handler import IFileHandler
from dtos.response.risk_analysis import RiskAnalysisResponse


class AnalyzePDFUseCase(BaseUseCase[bytes, RiskAnalysisResponse]):
    """Caso de uso: analiza un PDF; usa un IFileHandler especializado para PDF.

    Simplifica reutilizando el mismo handler modular que el pipeline de adjuntos.
    Solo se aprovecha el texto extraído; se ignoran imágenes en este caso.
    """

    def __init__(self, service: RiskAnalysisService, pdf_handler: IFileHandler):
        super().__init__()
        self.service = service
        self.pdf_handler = pdf_handler

    async def execute(self, pdf_bytes: bytes) -> RiskAnalysisResponse:
        if not pdf_bytes:
            return RiskAnalysisResponse.empty()
        # El handler espera filename y content_type; aquí damos valores básicos.
        display_text, _images, _raw_cache = await self.pdf_handler.handle(
            file_doc=None,
            filename="document.pdf",
            content_type="application/pdf",
            data=pdf_bytes,
        )
        # display_text tiene el prefijo 'PDF ... texto extraído:'; extraemos cuerpo tras primera línea.
        body = display_text.split("\n", 1)
        text_content = body[1] if len(body) > 1 else display_text
        txt = (text_content or "").strip()
        if not txt:
            return RiskAnalysisResponse.empty()
        return self.service.analyze_text(txt)

    def _extract_ruc(self, text: str) -> str | None:
        m = re.search(r"\b(\d{13})\b", text)
        return m.group(1) if m else None
