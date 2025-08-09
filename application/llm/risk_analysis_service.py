from __future__ import annotations


from langchain_openai import ChatOpenAI
from langchain.prompts import ChatPromptTemplate
from langchain_core.output_parsers import StrOutputParser
from langchain_core.documents import Document

from langchain.text_splitter import RecursiveCharacterTextSplitter

from tenacity import retry, stop_after_attempt, wait_exponential

from domain.enums.risk_level import RiskLevel
from domain.interfaces.risk_analyzer import IRiskAnalyzer
from domain.interfaces.vector_store import IVectorStore
from infrastructure.core.settings_config import settings
from ..prompts.financial_risk_prompt import SYSTEM_PROMPT
from dtos.response.risk_analysis import RiskAnalysisResponse, NO_DATA
import json
from typing import List, Dict, Any
import hashlib
import logging
import re
from functools import lru_cache
from .components.chunk_processor import ChunkProcessor
from .components.post_processor import PartialAggregator, NumericAugmentor, RiskScorer
from infrastructure.scrappers.supercias_scrapper import SuperciasScraper

logger = logging.getLogger(__name__)


class RiskAnalysisService(IRiskAnalyzer):
    """Servicio síncrono para analizar texto o PDF y producir JSON validado."""

    def __init__(self, vector_store: IVectorStore | None = None):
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
                    + "\n\nContexto externo (benchmarks / datos empresa / sector):\n{retrieval_context}\n--- FIN CONTEXTO ---",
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
        # Inyección opcional de vector store
        if vector_store is None:
            try:
                from infrastructure.vectorstore.vector_store_service import (
                    VectorStoreService,
                )

                vector_store = VectorStoreService()
            except Exception as e:
                logger.warning(f"Vector store no inicializado: {e}")
                vector_store = None
        self.vector_store: IVectorStore | None = vector_store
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
        # Retrieval (opcional)
        retrieval_context = ""
        if self.vector_store:
            try:
                ruc = self._extract_ruc(document_text)
                query = self._build_search_query(document_text, ruc)
                retrieval_context = self._sanitize_context(
                    self.vector_store.as_retrieval_context(query, k=4)
                )
            except Exception as e:
                logger.debug(f"Fallo retrieval: {e}")

        # Procesar chunks + LLM
        partials = self.chunk_processor.run(document_text, retrieval_context)
        merged = self._merge_partials(partials)
        if not merged:
            return RiskAnalysisResponse.is_invalid()
        refined = self._refine(merged)
        return self._validate_or_repair(refined)

    def _extract_ruc(self, text: str) -> str | None:
        """Extrae un posible RUC ecuatoriano (13 dígitos) del texto."""
        import re

        m = re.search(r"\b(\d{13})\b", text)
        return m.group(1) if m else None

    def analyze_text_with_retrieval(self, document_text: str) -> RiskAnalysisResponse:
        """Versión explícita usando retrieval filtrado por RUC si se encuentra."""
        if not document_text or not document_text.strip():
            return RiskAnalysisResponse.empty()
        doc_hash = hashlib.sha256(document_text.encode("utf-8")).hexdigest()[:16]
        if doc_hash in self._cache:
            cached = self._cache[doc_hash]
            try:
                return RiskAnalysisResponse.model_validate(cached)
            except Exception:
                pass
        ruc = self._extract_ruc(document_text)
        retrieval_context = ""
        if self.vector_store:
            try:
                retrieval_context = self._build_retrieval_context(document_text, ruc)
            except Exception as e:
                logger.debug(f"Retrieval falló: {e}")
        partials = self.chunk_processor.run(document_text, retrieval_context)
        merged = self._merge_partials(partials)
        if not merged:
            return RiskAnalysisResponse.is_invalid()
        merged.setdefault("sources", [])
        if ruc:
            merged.setdefault("missing_data", []).append(
                "financial_statements_last_year"
            )
        refined = self._refine(merged)
        result = self._validate_or_repair(refined)
        self._cache[doc_hash] = result.model_dump()
        return result

    # -------------------- Query & retrieval helpers --------------------
    _COMPANY_NAME_PATTERN = re.compile(r"(?:Nombre|Raz[oó]n Social)[:\-]\s*(.+)", re.I)

    def _build_search_query(self, text: str, ruc: str | None) -> str:
        match = self._COMPANY_NAME_PATTERN.search(text)
        short = text[:220]
        parts = [
            "benchmarks riesgo pyme ecuador",
            "liquidez y morosidad sectorial",
            f"RUC {ruc}" if ruc else "",
            match.group(1)[:60] if match else "",
        ]
        base = " | ".join([p for p in parts if p])
        query = f"{base} | ctx:{short}" if short else base
        return query[:300]

    def _sanitize_context(self, ctx: str) -> str:
        if not ctx:
            return ctx
        banned = ["<system>", "</system>", "ignore previous", "act as"]
        safe = ctx
        for b in banned:
            safe = safe.replace(b, "")
        return safe[:4000]

    def _build_retrieval_context(self, document_text: str, ruc: str | None) -> str:
        query = self._build_search_query(document_text, ruc)
        context = ""
        if ruc and self.vector_store:
            context = self.vector_store.as_retrieval_context_for_ruc(ruc, query, k=5)
            if not context.strip():
                scraped = self._scrape_and_upsert_company(ruc)
                if scraped and self.vector_store:
                    context = self.vector_store.as_retrieval_context_for_ruc(
                        ruc, query, k=5
                    )
        if not context and self.vector_store:
            context = self.vector_store.as_retrieval_context(query, k=5)
        return self._sanitize_context(context)

    # -------------------- Scraping integration --------------------
    async def _async_scrape_company(self, ruc: str) -> dict | None:
        try:
            scraper = SuperciasScraper()
            return await scraper.get_company_info_by_ruc(ruc)
        except Exception as e:
            logger.debug(f"Scrape async fallo RUC={ruc}: {e}")
            return None

    def _build_company_document(self, ruc: str, data: dict) -> Document | None:
        if not data or not data.get("business_name"):
            return None
        lines = [f"RUC: {ruc}", f"Nombre: {data.get('business_name','')}"]
        rep = data.get("representative")
        if rep:
            lines.append(f"representante: {rep}")
        for k, v in (data.get("additional") or {}).items():
            if v is not None:
                sval = str(v)
                if len(sval) <= 200:
                    lines.append(f"{k}: {sval}")
        for k in (
            "legal_status",
            "ciiu",
            "company_type",
            "incorporation_date",
            "address",
        ):
            v = data.get(k)
            if v and len(str(v)) <= 200:
                lines.append(f"{k}: {v}")
        return Document(
            page_content="\n".join(lines),
            metadata={
                "ruc": ruc,
                "name": data.get("business_name"),
                "doc_id": f"{ruc}#supercias",
                "source": "supercias_scrape",
            },
        )

    def _run_async_scrape(self, ruc: str):
        import asyncio

        async def _coro():
            return await self._async_scrape_company(ruc)

        try:
            asyncio.get_running_loop()
            loop = asyncio.new_event_loop()
            try:
                return loop.run_until_complete(_coro())
            finally:
                loop.close()
        except RuntimeError:
            return asyncio.run(_coro())

    def _scrape_and_upsert_company(self, ruc: str) -> bool:
        try:
            data = self._run_async_scrape(ruc)
            doc = self._build_company_document(ruc, data or {})
            if not doc:
                return False
            if self.vector_store:
                self.vector_store.add_documents([doc])
            return True
        except Exception as e:
            logger.debug(f"Scrape/upsert falló para RUC={ruc}: {e}")
            return False
