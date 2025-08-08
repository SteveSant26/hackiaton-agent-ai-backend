from __future__ import annotations

from typing import Optional

from langchain_openai import ChatOpenAI
from langchain.prompts import ChatPromptTemplate
from langchain_core.output_parsers import StrOutputParser
from langchain.text_splitter import RecursiveCharacterTextSplitter
from tenacity import retry, stop_after_attempt, wait_exponential

from infrastructure.core.settings_config import settings
from prompts.financial_risk_prompt import SYSTEM_PROMPT
from .schemas import RiskAnalysisOutput, NO_DATA


class RiskAnalysisService:
    """Servicio síncrono para analizar texto o PDF y producir JSON validado."""

    def __init__(self):
        s = settings.agent_settings
        self.model_name = getattr(s, "model_name", "gpt-4o-mini")
        self.temperature = getattr(s, "temperature", 0.0)
        self.chunk_size = getattr(s, "chunk_size", 1200)
        self.chunk_overlap = getattr(s, "chunk_overlap", 50)

        self.llm = ChatOpenAI(
            model=self.model_name,
            temperature=self.temperature,
            max_tokens=1200,
            api_key=s.openai_api_key,
        )
        self.prompt = ChatPromptTemplate.from_messages(
            [
                ("system", SYSTEM_PROMPT),
                ("human", "Aquí está el texto extraído del documento:\n\n{document_text}"),
            ]
        )
        self.chain = self.prompt | self.llm | StrOutputParser()

    def _build_chunks(self, text: str) -> list[str]:
        ts = RecursiveCharacterTextSplitter(
            chunk_size=self.chunk_size, chunk_overlap=self.chunk_overlap
        )
        return ts.split_text(text)

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=0.5, min=1, max=8))
    def _invoke(self, text: str) -> str:
        return self.chain.invoke({"document_text": text})

    def analyze_text(self, document_text: str) -> RiskAnalysisOutput:
        if not document_text or not document_text.strip():
            return RiskAnalysisOutput.empty()

        chunks = self._build_chunks(document_text)
        # Para simplicidad, analizamos el primer chunk de forma determinista y opcionalmente fusionamos
        raw = self._invoke(chunks[0])
        try:
            # Asegurar que solo haya JSON en salida: localizar primera/última llave
            start = raw.find("{")
            end = raw.rfind("}")
            json_str = raw[start : end + 1] if start != -1 and end != -1 else raw
            return RiskAnalysisOutput.model_validate_json(json_str)
        except Exception:
            # Devolver estructura mínima con mensaje
            return RiskAnalysisOutput(
                resumen="Análisis parcial o formato inesperado de salida del LLM",
                datos_clave={
            "ventas": NO_DATA,
            "flujo_caja": NO_DATA,
            "activos": NO_DATA,
            "pasivos": NO_DATA,
                },
                riesgo="medio",
                justificacion="No se pudo validar completamente la respuesta del modelo.",
            )

    def analyze_pdf(self, file_path: str) -> RiskAnalysisOutput:
        from langchain_community.document_loaders import PyPDFLoader

        loader = PyPDFLoader(file_path)
        pages = loader.load()
        text = "\n\n".join(doc.page_content for doc in pages)
        return self.analyze_text(text)
