from __future__ import annotations


from langchain_openai import ChatOpenAI
from langchain.prompts import ChatPromptTemplate
from langchain_core.output_parsers import StrOutputParser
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
        # Inyección opcional de vector store
        if vector_store is None:
            try:
                from infrastructure.vectorstore.vector_store_service import VectorStoreService
                vector_store = VectorStoreService()
            except Exception as e:
                logger.warning(f"Vector store no inicializado: {e}")
                vector_store = None
        self.vector_store: IVectorStore | None = vector_store
        # Caché simple en memoria (hash documento -> resultado serializado)
        self._cache = {}

    def _build_chunks(self, text: str) -> list[str]:
        ts = RecursiveCharacterTextSplitter(
            chunk_size=self.agent_settings.chunk_size,
            chunk_overlap=self.agent_settings.chunk_overlap,
        )
        return ts.split_text(text)

    @retry(
        stop=stop_after_attempt(3), wait=wait_exponential(multiplier=0.5, min=1, max=8)
    )
    def _invoke(
        self,
        text: str,
        chunk_index: int,
        total_chunks: int,
        retrieval_context: str,
    ) -> str:
        return self.chain.invoke(
            {
                "document_text": text,
                "chunk_index": chunk_index,
                "total_chunks": total_chunks,
                "retrieval_context": retrieval_context,
            }
        )

    def _safe_json_slice(self, raw: str) -> str:
        start = raw.find("{")
        end = raw.rfind("}")
        return raw[start : end + 1] if start != -1 and end != -1 else raw

    def _parse_partial(self, raw: str) -> Dict[str, Any]:
        js = self._safe_json_slice(raw)
        try:
            return json.loads(js)
        except Exception:
            return {}

    def _map_chunks(
        self, chunks: List[str], retrieval_context: str
    ) -> List[Dict[str, Any]]:
        partials = []
        total = len(chunks)
        for idx, ch in enumerate(chunks):
            try:
                raw = self._invoke(ch, idx, total, retrieval_context)
                partials.append(self._parse_partial(raw))
            except Exception as e:
                logger.warning(f"LLM chunk {idx} failed: {e}")
        return partials

    def _merge_partials(self, partials: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Fusiona salidas chunk; lógica simplificada para reducir complejidad."""
        valid = [p for p in partials if p]
        if not valid:
            return {}
        base = valid[0]
        numeric_fields = ("sales", "cash_flow", "assets", "liabilities")
        key_data = dict.fromkeys(numeric_fields, NO_DATA)
        summaries: List[str] = []
        factors: List[Dict[str, Any]] = []
        sources: List[Dict[str, Any]] = []
        missing: set = set()
        recs: set = set()

        def pick_numeric(p: Dict[str, Any]):
            kd = p.get("key_data") or {}
            for f in numeric_fields:
                v = kd.get(f)
                if v and v != NO_DATA and key_data[f] == NO_DATA:
                    key_data[f] = v

        for p in valid:
            s = p.get("summary")
            if s:
                summaries.append(s)
            pick_numeric(p)
            factors.extend(p.get("factors") or [])
            sources.extend(p.get("sources") or [])
            missing.update(p.get("missing_data") or [])
            recs.update(p.get("recommendations") or [])

        merged = {
            **base,
            "summary": " | ".join(dict.fromkeys(summaries))[:800],
            "key_data": key_data,
            "factors": factors[:6],
            "sources": sources[:6],
            "missing_data": list(missing)[:10],
            "recommendations": list(recs)[:10],
        }

        merged.update(self._pick_best_risk(valid, merged))
        return merged

    def _pick_best_risk(self, partials: List[Dict[str, Any]], current: Dict[str, Any]) -> Dict[str, Any]:
        priority = {"alto": 3, "medio": 2, "bajo": 1}
        best_level = str(current.get("risk", "medio"))
        best_score = int(current.get("risk_score", 50))
        for p in partials:
            rl = p.get("risk")
            if isinstance(rl, str) and priority.get(rl, 0) > priority.get(best_level, 0):
                best_level = rl
                best_score = int(p.get("risk_score", best_score))
        return {"risk": best_level, "risk_score": best_score}

    def _refine(self, merged: Dict[str, Any]) -> Dict[str, Any]:
        """(Opcional) Podríamos hacer segunda pasada. De momento retorna tal cual."""
        # Derivar normalizaciones numéricas y ratios si faltan
        try:
            merged = self._augment_with_numeric_derivations(merged)
        except Exception as e:
            logger.debug(f"Augment failed: {e}")
        return merged

    _NUMBER_PATTERN = re.compile(
        r"(?P<prefix>ventas|sales|ingresos|revenue|activos|assets|pasivos|liabilities|cash flow|flujo de caja)[^\d]{0,20}(?P<value>[\$€]?\s?[-+]?\d+[\d.,]*)",
        re.IGNORECASE,
    )

    def _extract_numbers(self, text: str) -> dict:
        results = {}
        for m in self._NUMBER_PATTERN.finditer(text):
            key_raw = m.group("prefix").lower()
            value_raw = m.group("value")
            value_clean = value_raw.replace("$", "").replace("€", "").replace(",", "").strip()
            try:
                val = float(re.findall(r"[-+]?\d*\.?\d+", value_clean)[0])
            except Exception:
                continue
            if any(k in key_raw for k in ["venta", "sale", "ingreso", "revenue"]):
                results.setdefault("sales", val)
            elif any(k in key_raw for k in ["cash", "flujo"]):
                results.setdefault("cash_flow", val)
            elif any(k in key_raw for k in ["activo", "asset"]):
                results.setdefault("assets", val)
            elif any(k in key_raw for k in ["pasivo", "liabil"]):
                results.setdefault("liabilities", val)
        return results

    def _compute_ratios(self, numbers: dict) -> dict:
        ratios = {}
        assets = numbers.get("assets")
        liabilities = numbers.get("liabilities")
        sales = numbers.get("sales")
        cash_flow = numbers.get("cash_flow")
        if assets and liabilities and assets > 0:
            ratios["debt_to_assets"] = round(liabilities / assets, 4)
        if sales and cash_flow and sales != 0:
            ratios["cash_flow_margin"] = round(cash_flow / sales, 4)
        return ratios

    def _augment_with_numeric_derivations(self, merged: Dict[str, Any]) -> Dict[str, Any]:  # noqa: C901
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

    def _inject_numbers(self, normalized_numbers: Dict[str, Any], extracted_nums: Dict[str, Any]) -> bool:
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
        normalized_numbers = (extracted.get("normalized_numbers") or {})
        ratio_input = {k.replace("_usd", ""): v for k, v in normalized_numbers.items() if isinstance(v, (int, float))}
        ratios = self._compute_ratios(ratio_input)
        if ratios:
            derived = extracted.get("derived_ratios") or {}
            for rk, rv in ratios.items():
                derived.setdefault(rk, rv)
            extracted["derived_ratios"] = derived
            merged["extracted"] = extracted
        try:
            score, level, rationale = self._compute_risk_score(extracted.get("derived_ratios") or {})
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
                base += 15; rationale_parts.append(f"debt_to_assets={dta} muy bajo (+15)")
            elif dta <= 0.6:
                base += 8; rationale_parts.append(f"debt_to_assets={dta} moderado (+8)")
            elif dta <= 0.8:
                base += 0; rationale_parts.append(f"debt_to_assets={dta} aceptable (+0)")
            else:
                base -= 15; rationale_parts.append(f"debt_to_assets={dta} alto (-15)")
        cfm = ratios.get("cash_flow_margin")
        if cfm is not None:
            if cfm >= 0.25:
                base += 15; rationale_parts.append(f"cash_flow_margin={cfm} fuerte (+15)")
            elif cfm >= 0.15:
                base += 8; rationale_parts.append(f"cash_flow_margin={cfm} bueno (+8)")
            elif cfm >= 0.05:
                base += 0; rationale_parts.append(f"cash_flow_margin={cfm} bajo (+0)")
            else:
                base -= 10; rationale_parts.append(f"cash_flow_margin={cfm} crítico (-10)")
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

        chunks = self._build_chunks(document_text)
        # Query básica: primeras 400 chars
        retrieval_context = ""
        if self.vector_store:
            try:
                retrieval_context = self.vector_store.as_retrieval_context(
                    document_text[:400], k=4
                )
            except Exception as e:
                logger.debug(f"Fallo retrieval: {e}")
        partials = self._map_chunks(chunks, retrieval_context)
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
        chunks = self._build_chunks(document_text)
        partials = self._map_chunks(chunks, retrieval_context)
        merged = self._merge_partials(partials)
        if not merged:
            return RiskAnalysisResponse.is_invalid()
        merged.setdefault("sources", [])
        if ruc:
            merged.setdefault("missing_data", []).append("financial_statements_last_year")
        refined = self._refine(merged)
        result = self._validate_or_repair(refined)
        # Cachear resultado
        self._cache[doc_hash] = result.model_dump()
        return result

    # -------------------- RAG helpers --------------------
    def _build_retrieval_context(self, document_text: str, ruc: str | None) -> str:
        base_query = document_text[:400]
        context = ""
        if ruc and self.vector_store:
            context = self.vector_store.as_retrieval_context_for_ruc(ruc, base_query, k=5)
            if not context.strip():
                scraped = self._scrape_and_upsert_company(ruc)
                if scraped and self.vector_store:
                    context = self.vector_store.as_retrieval_context_for_ruc(ruc, base_query, k=5)
        if not context and self.vector_store:
            context = self.vector_store.as_retrieval_context(base_query, k=5)
        return context

    def _scrape_and_upsert_company(self, ruc: str) -> bool:
        try:
            scraper = SuperciasScraper()
            import asyncio
            data = asyncio.run(scraper.get_company_info_by_ruc(ruc))
            if not data or not data.get("business_name"):
                return False
            # Construir documento y añadir (upsert naive: agregar texto, Chroma no borra duplicados)
            content_lines = [f"RUC: {ruc}", f"Nombre: {data.get('business_name','')}"]
            for k, v in data.items():
                if k in ("tax_id", "business_name") or not v:
                    continue
                val = str(v)
                if len(val) > 400:
                    continue
                content_lines.append(f"{k}: {val}")
            from langchain.schema import Document
            doc = Document(page_content="\n".join(content_lines), metadata={"ruc": ruc, "name": data.get("business_name")})
            if self.vector_store:
                self.vector_store.add_documents([doc])
            return True
        except Exception as e:
            logger.debug(f"Scrape/upsert falló para RUC={ruc}: {e}")
            return False
