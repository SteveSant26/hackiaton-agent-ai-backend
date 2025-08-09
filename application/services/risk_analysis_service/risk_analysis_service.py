from __future__ import annotations

import hashlib
import logging
import re  # retained only for legacy pattern constant; will be removed later if unused
from typing import Any, Dict, List

from langchain.prompts import ChatPromptTemplate
from langchain.text_splitter import RecursiveCharacterTextSplitter
from langchain_core.output_parsers import StrOutputParser
from langchain_openai import ChatOpenAI

from domain.interfaces.risk_analyzer import IRiskAnalyzer
from dtos.response.risk_analysis import NO_DATA, RiskAnalysisResponse
from infrastructure.core.settings_config import settings

from ...prompts.financial_risk_prompt import SYSTEM_PROMPT
from .components.chunk_processor import ChunkProcessor
from .components.post_processor import (NumericAugmentor, PartialAggregator,
                                        RiskScorer)

logger = logging.getLogger(__name__)


class RiskAnalysisService(IRiskAnalyzer):
    """Servicio de análisis de riesgo enfocado en procesamiento de texto y LLM.

    Nota: La lógica de retrieval / scraping se externalizó a servicios RAG.
    """

    def __init__(self):
        self.agent_settings = settings.agent_settings

        self.llm = ChatOpenAI(
            model=self.agent_settings.model_name,
            temperature=self.agent_settings.temperature,
            api_key=self.agent_settings.openai_api_key,
        )
        self.prompt = ChatPromptTemplate.from_messages(
            [
                (
                    "system",
                    SYSTEM_PROMPT
                    + "\n\nContexto externo opcional:\n{retrieval_context}\n--- FIN CONTEXTO ---",
                ),
                (
                    "human",
                    "Texto del documento (chunk {chunk_index} de {total_chunks}):\n\n{document_text}",
                ),
            ]
        )
        self.chain = self.prompt | self.llm | StrOutputParser()
        # Componentes
        self.chunk_processor = ChunkProcessor(
            splitter_factory=lambda: RecursiveCharacterTextSplitter(
                chunk_size=self.agent_settings.chunk_size,
                chunk_overlap=self.agent_settings.chunk_overlap,
            ),
            chain=self.chain,
        )
        self.aggregator = PartialAggregator()
        self.numeric = NumericAugmentor()
        self.risk_scorer = RiskScorer()
        # Caché simple en memoria (hash documento -> resultado serializado)
        self._cache = {}

    # Delegated aggregation & risk picking
    def _merge_partials(self, partials: List[Dict[str, Any]]) -> Dict[str, Any]:
        merged = self.aggregator.aggregate(partials)
        if not merged:
            return {}
        merged.update(self.risk_scorer.pick_best_risk(partials, merged))
        return merged

    def _refine(self, merged: Dict[str, Any]) -> Dict[str, Any]:
        """(Opcional) Podríamos hacer segunda pasada. De momento retorna tal cual."""
        # Derivar normalizaciones numéricas y ratios si faltan
        try:
            merged = self._augment_with_numeric_derivations(merged)
        except Exception as e:
            logger.debug(f"Augment failed: {e}")
        return merged

    def _extract_numbers(self, text: str) -> dict:
        return self.numeric.extract_numbers(text)

    def _compute_ratios(self, numbers: dict) -> dict:
        return self.numeric.compute_ratios(numbers)

    def _augment_with_numeric_derivations(
        self, merged: Dict[str, Any]
    ) -> Dict[str, Any]:  # noqa: C901
        mining_text = self._collect_mining_text(merged)
        extracted_nums = self._extract_numbers(mining_text)
        extracted = merged.get("extracted") or {}
        normalized_numbers = extracted.get("normalized_numbers") or {}
        if self._inject_numbers(normalized_numbers, extracted_nums):
            extracted["normalized_numbers"] = normalized_numbers
            merged["extracted"] = extracted
        self._derive_and_score(merged)
        return merged

    def _collect_mining_text(self, merged: Dict[str, Any]) -> str:
        parts = [merged.get("summary", ""), merged.get("justification", "")]
        kd = merged.get("key_data", {}) or {}
        parts.extend(v for v in kd.values() if isinstance(v, str))
        return "\n".join(parts)

    def _inject_numbers(
        self, normalized_numbers: Dict[str, Any], extracted_nums: Dict[str, Any]
    ) -> bool:
        changed = False
        for k, v in extracted_nums.items():  # loop simple
            field = f"{k}_usd" if not k.endswith("_usd") else k
            existing = normalized_numbers.get(field)
            if existing in (None, NO_DATA):
                normalized_numbers[field] = v
                changed = True
        return changed

    def _derive_and_score(self, merged: Dict[str, Any]):
        extracted = merged.get("extracted") or {}
        normalized_numbers = extracted.get("normalized_numbers") or {}
        ratio_input = {
            k.replace("_usd", ""): v
            for k, v in normalized_numbers.items()
            if isinstance(v, (int, float))
        }
        ratios = self._compute_ratios(ratio_input)
        if ratios:
            derived = extracted.get("derived_ratios") or {}
            for rk, rv in ratios.items():
                derived.setdefault(rk, rv)
            extracted["derived_ratios"] = derived
            merged["extracted"] = extracted
        try:
            score, level, rationale = self._compute_risk_score(
                extracted.get("derived_ratios") or {}
            )
            merged["risk_score"] = score
            merged["risk"] = level
            just = merged.get("justification") or ""
            if rationale and rationale not in just:
                merged["justification"] = (just + " | Ratios: " + rationale).strip()
        except Exception as e:
            logger.debug(f"risk_score compute failed: {e}")

    def _compute_risk_score(self, ratios: Dict[str, float]) -> tuple[int, str, str]:
        """Deriva puntaje y nivel a partir de ratios financieros.

        Reglas heurísticas (pueden ajustarse):
        - debt_to_assets: menor mejor
        - cash_flow_margin: mayor mejor
        Base 50 y se ajusta según umbrales.
        """
        base = 50
        rationale_parts = []
        dta = ratios.get("debt_to_assets")
        if dta is not None:
            if dta <= 0.3:
                base += 15
                rationale_parts.append(f"debt_to_assets={dta} muy bajo (+15)")
            elif dta <= 0.6:
                base += 8
                rationale_parts.append(f"debt_to_assets={dta} moderado (+8)")
            elif dta <= 0.8:
                base += 0
                rationale_parts.append(f"debt_to_assets={dta} aceptable (+0)")
            else:
                base -= 15
                rationale_parts.append(f"debt_to_assets={dta} alto (-15)")
        cfm = ratios.get("cash_flow_margin")
        if cfm is not None:
            if cfm >= 0.25:
                base += 15
                rationale_parts.append(f"cash_flow_margin={cfm} fuerte (+15)")
            elif cfm >= 0.15:
                base += 8
                rationale_parts.append(f"cash_flow_margin={cfm} bueno (+8)")
            elif cfm >= 0.05:
                base += 0
                rationale_parts.append(f"cash_flow_margin={cfm} bajo (+0)")
            else:
                base -= 10
                rationale_parts.append(f"cash_flow_margin={cfm} crítico (-10)")
        # Clamp
        score = max(0, min(100, int(round(base))))
        if score >= 70:
            level = "bajo"
        elif score >= 40:
            level = "medio"
        else:
            level = "alto"
        return score, level, "; ".join(rationale_parts)

    def _validate_or_repair(self, data: Dict[str, Any]) -> RiskAnalysisResponse:
        try:
            return RiskAnalysisResponse.model_validate(data)
        except Exception as e:
            # Intento de reparación mínimo: construir estructura requerida
            logger.debug(f"Repair attempt due to: {e}")
            repaired = RiskAnalysisResponse.empty().model_dump()
            for k, v in data.items():
                if k in repaired and v is not None:
                    repaired[k] = v
            try:
                return RiskAnalysisResponse.model_validate(repaired)
            except Exception:
                return RiskAnalysisResponse.is_invalid()

    def analyze_text(self, document_text: str) -> RiskAnalysisResponse:
        if not document_text or not document_text.strip():
            return RiskAnalysisResponse.empty()

        doc_hash = hashlib.sha256(document_text.encode("utf-8")).hexdigest()[:12]
        logger.info(f"Starting risk analysis doc_hash={doc_hash}")
        # Procesar chunks sin retrieval interno (contexto vacío)
        partials = self.chunk_processor.run(document_text, "")
        merged = self._merge_partials(partials)
        if not merged:
            return RiskAnalysisResponse.is_invalid()
        refined = self._refine(merged)
        return self._validate_or_repair(refined)

    # Método legacy analyze_text_with_retrieval eliminado (responsabilidad movida a capa RAG externa)

    # --- Nuevo: análisis usando contexto ya preparado externamente --- #
    def analyze_text_with_context(
        self, document_text: str, retrieval_context: str
    ) -> RiskAnalysisResponse:
        if not document_text or not document_text.strip():
            return RiskAnalysisResponse.empty()
        doc_hash = hashlib.sha256(document_text.encode("utf-8")).hexdigest()[:14]
        if doc_hash in self._cache:
            cached = self._cache[doc_hash]
            try:
                return RiskAnalysisResponse.model_validate(cached)
            except Exception:
                pass
        safe_ctx = self._sanitize_context(retrieval_context or "")
        partials = self.chunk_processor.run(document_text, safe_ctx)
        merged = self._merge_partials(partials)
        if not merged:
            return RiskAnalysisResponse.is_invalid()
        refined = self._refine(merged)
        result = self._validate_or_repair(refined)
        self._cache[doc_hash] = result.model_dump()
        return result

    def _sanitize_context(self, ctx: str) -> str:
        if not ctx:
            return ctx
        banned = ["<system>", "</system>", "ignore previous", "act as"]
        safe = ctx
        for b in banned:
            safe = safe.replace(b, "")
        return safe[:4000]

    # Eliminadas funciones de scraping y construcción de contexto (responsabilidad externa)
