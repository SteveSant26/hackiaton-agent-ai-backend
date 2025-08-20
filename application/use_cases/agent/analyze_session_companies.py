from __future__ import annotations
"""Use case: Analiza todas las compañías mencionadas (RUC detectado) en una sesión y genera resumen LLM.

Pipeline:
1. Extraer todos los RUC (13 dígitos) únicos de los mensajes de la sesión (rol usuario y agente) con regex validando formato.
2. Para cada RUC: obtener dashboard (GetDashboardDataUseCase) y generar insights individuales (GenerateCompanyInsightsUseCase).
3. Componer un payload consolidado y pedir a un LLM un meta-resumen comparativo.
4. Retornar estructura: { companies: [...], aggregate_insights: {...} }

Defensas:
- Límite máximo de compañías analizadas (default 10) para acotar costo.
- Si LLM falla se devuelve aggregate_insights = None.
"""
import re
from typing import Any, Dict, List, Optional

from application.use_cases.base_use_case import BaseUseCase
from application.use_cases.get_dashboard_data import GetDashboardDataUseCase
from application.use_cases.company.get_company_by_ruc import GetCompanyByRucUseCase
from application.use_cases.generate_company_insights import GenerateCompanyInsightsUseCase
from domain.repositories.agent_repository import IAgentRepository
from domain.interfaces.llm import IChatLLMFactory

_SESSION_META_SYSTEM = (
    "Eres un analista senior de riesgo y mercado. Te daré múltiples empresas con sus insights individuales. "
    "Debes sintetizar un análisis comparativo: ranking por solidez/riesgo, principales divergencias, oportunidades comunes y alertas. "
    "Devuelve SOLO JSON con claves: overview, ranking, common_opportunities, common_risks, diversification_comment, action_recommendations. "
    "ranking es una lista de objetos {tax_id, score, risk_class, position}. Las listas restantes son arrays de strings."
)

class AnalyzeSessionCompaniesUseCase(BaseUseCase):
    def __init__(
        self,
        agent_repository: IAgentRepository,
        dashboard_uc: GetDashboardDataUseCase,
        company_profile_uc: GetCompanyByRucUseCase,
        insights_uc: GenerateCompanyInsightsUseCase,
        llm_factory: IChatLLMFactory,
        max_companies: int = 10,
    ) -> None:
        super().__init__()
        self.agent_repository = agent_repository
        self.dashboard_uc = dashboard_uc
        self.company_profile_uc = company_profile_uc
        self.insights_uc = insights_uc
        self.llm_factory = llm_factory
        self.max_companies = max_companies
        self._ruc_regex = re.compile(r"\b(\d{13})\b")

    async def execute(self, *, user_id: str, session_id: str) -> Dict[str, Any]:  # type: ignore[override]
        messages = await self.agent_repository.list_messages(user_id=user_id, session_id=session_id, limit=None)
        corpus = "\n".join(m.content or "" for m in messages)
        rucs = self._extract_unique_rucs(corpus)
        self.logger.info("[AnalyzeSessionCompanies] session=%s detected_rucs=%s", session_id, rucs)
        companies: List[Dict[str, Any]] = []
        for ruc in rucs[: self.max_companies]:
            try:
                # Asegurar que exista perfil básico en base si no hay registro previo
                try:
                    await self.company_profile_uc.execute(ruc)
                except Exception:
                    # Si el scraper falla, continuamos: el dashboard responderá incompleto
                    pass
                dashboard = await self.dashboard_uc.execute(ruc, recalc=False)
                dashboard.setdefault("scenarios", [])
                insights = await self.insights_uc.execute(dashboard)
                companies.append({
                    "tax_id": ruc,
                    "dashboard": dashboard,
                    "insights": insights,
                })
            except Exception as e:  # pragma: no cover
                self.logger.exception("[AnalyzeSessionCompanies] error tax_id=%s", ruc)
                companies.append({
                    "tax_id": ruc,
                    "error": str(e),
                })
        aggregate_insights = await self._compute_aggregate(companies)
        return {
            "session_id": session_id,
            "company_count": len(companies),
            "companies": companies,
            "aggregate_insights": aggregate_insights,
        }

    def _extract_unique_rucs(self, text: str) -> List[str]:
        found = self._ruc_regex.findall(text or "")
        seen = set()
        ordered: List[str] = []
        for r in found:
            if r not in seen and self._basic_validate(r):
                seen.add(r)
                ordered.append(r)
        return ordered

    def _basic_validate(self, ruc: str) -> bool:
        return (
            len(ruc) == 13
            and ruc.isdigit()
            and not ruc.startswith("00")
            and not ruc.endswith("000")
        )

    async def _compute_aggregate(self, companies: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
        if not companies:
            return None
        llm = self.llm_factory.create(model="llama-3.1-8b-instant", temperature=0.2)
        # Build condensed input
        simplified: List[Dict[str, Any]] = []
        for c in companies:
            dash = c.get("dashboard") or {}
            score = (dash.get("score") or {})
            simplified.append({
                "tax_id": c.get("tax_id"),
                "score": score.get("score"),
                "risk_class": score.get("risk_class"),
                "limit": score.get("recommended_credit_limit"),
                "key_factors": (c.get("insights") or {}).get("key_factors"),
                "warnings": (c.get("insights") or {}).get("warnings"),
            })
        user_payload = {
            "companies": simplified,
        }
        messages = [
            {"role": "system", "content": _SESSION_META_SYSTEM},
            {"role": "user", "content": f"Analiza comparativamente el JSON:\n{user_payload}"},
        ]
        try:
            resp = llm.invoke(messages)
            raw = getattr(resp, "content", None)
            if not raw:
                return None
            import json as _json
            txt = raw if isinstance(raw, str) else str(raw)
            start = txt.find("{")
            end = txt.rfind("}")
            if start == -1 or end == -1:
                return None
            blob = txt[start:end+1]
            data = _json.loads(blob)
            # Minimal defaults
            data.setdefault("overview", "")
            data.setdefault("ranking", [])
            for key in ["common_opportunities", "common_risks", "diversification_comment", "action_recommendations"]:
                data.setdefault(key, [] if key.endswith("s") else "")
            return data
        except Exception:  # pragma: no cover
            return None

__all__ = ["AnalyzeSessionCompaniesUseCase"]
