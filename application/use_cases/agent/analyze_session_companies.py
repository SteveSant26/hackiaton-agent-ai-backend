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
from domain.repositories.social_footprint_repository import ISocialFootprintRepository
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
        social_footprint_repo: ISocialFootprintRepository,
        llm_factory: IChatLLMFactory,
        max_companies: int = 10,
    ) -> None:
        super().__init__()
        self.agent_repository = agent_repository
        self.dashboard_uc = dashboard_uc
        self.company_profile_uc = company_profile_uc
        self.insights_uc = insights_uc
        self.social_footprint_repo = social_footprint_repo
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
                
                # Obtener información de redes sociales
                social_footprints = await self.social_footprint_repo.find_by_company_tax_id(ruc)
                social_data = self._process_social_footprints(social_footprints)
                
                companies.append({
                    "tax_id": ruc,
                    "dashboard": dashboard,
                    "insights": insights,
                    "social_networks": social_data,
                })
            except Exception as e:  # pragma: no cover
                self.logger.exception("[AnalyzeSessionCompanies] error tax_id=%s", ruc)
                companies.append({
                    "tax_id": ruc,
                    "error": str(e),
                    "social_networks": None,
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

    def _process_social_footprints(self, footprints) -> Dict[str, Any]:
        """
        Procesa los footprints de redes sociales para generar un resumen estructurado.
        
        Args:
            footprints: Lista de SocialFootprint de la empresa
            
        Returns:
            Dict con información agregada de redes sociales
        """
        if not footprints:
            return self._empty_social_data()
        
        platforms_data = {}
        metrics = {"followers": 0, "following": 0, "verified": 0, "engagement": []}
        successful_count = 0
        
        for fp in footprints:
            platform_info = self._process_single_footprint(fp)
            platforms_data[fp.platform] = platform_info
            
            if fp.ok:
                successful_count += 1
                self._accumulate_metrics(fp, metrics)
        
        summary = self._calculate_summary(metrics)
        last_updated = self._get_last_updated(footprints)
        
        return {
            "total_platforms": len(footprints),
            "successful_platforms": successful_count,
            "platforms": platforms_data,
            "summary": summary,
            "last_updated": last_updated,
        }
    
    def _empty_social_data(self) -> Dict[str, Any]:
        """Retorna estructura vacía para datos sociales."""
        return {
            "total_platforms": 0,
            "successful_platforms": 0,
            "platforms": {},
            "summary": {
                "total_followers": 0,
                "total_following": 0,
                "verified_accounts": 0,
                "average_engagement": 0.0,
            },
            "last_updated": None,
        }
    
    def _process_single_footprint(self, fp) -> Dict[str, Any]:
        """Procesa un footprint individual."""
        platform_info = {
            "platform": fp.platform,
            "identifier": fp.identifier,
            "status": "success" if fp.ok else "error",
            "error": fp.error if not fp.ok else None,
            "fetched_at": fp.fetched_at,
        }
        
        if fp.ok and fp.data:
            platform_info.update(self._extract_platform_metrics(fp.data))
        
        return platform_info
    
    def _extract_platform_metrics(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """Extrae métricas de un footprint de plataforma."""
        return {
            "followers": data.get("followers", 0) or data.get("follower_count", 0),
            "following": data.get("following", 0) or data.get("following_count", 0),
            "verified": data.get("verified", False) or data.get("is_verified", False),
            "engagement_rate": data.get("engagement_rate", 0) or data.get("avg_engagement", 0),
            "posts_count": data.get("posts_count", 0),
            "bio": data.get("bio", "") or data.get("description", ""),
            "profile_url": data.get("profile_url", ""),
            "profile_image": data.get("profile_image", ""),
        }
    
    def _accumulate_metrics(self, fp, metrics: Dict[str, Any]) -> None:
        """Acumula métricas de un footprint."""
        if not fp.data:
            return
            
        followers = fp.data.get("followers", 0) or fp.data.get("follower_count", 0)
        following = fp.data.get("following", 0) or fp.data.get("following_count", 0)
        verified = fp.data.get("verified", False) or fp.data.get("is_verified", False)
        engagement = fp.data.get("engagement_rate", 0) or fp.data.get("avg_engagement", 0)
        
        if isinstance(followers, (int, float)) and followers > 0:
            metrics["followers"] += int(followers)
        if isinstance(following, (int, float)) and following > 0:
            metrics["following"] += int(following)
        if verified:
            metrics["verified"] += 1
        if isinstance(engagement, (int, float)) and engagement > 0:
            metrics["engagement"].append(float(engagement))
    
    def _calculate_summary(self, metrics: Dict[str, Any]) -> Dict[str, Any]:
        """Calcula el resumen de métricas."""
        engagement_scores = metrics["engagement"]
        avg_engagement = sum(engagement_scores) / len(engagement_scores) if engagement_scores else 0.0
        
        return {
            "total_followers": metrics["followers"],
            "total_following": metrics["following"],
            "verified_accounts": metrics["verified"],
            "average_engagement": round(avg_engagement, 4),
        }
    
    def _get_last_updated(self, footprints) -> Optional[str]:
        """Obtiene la fecha de actualización más reciente."""
        try:
            return max(fp.fetched_at for fp in footprints if fp.fetched_at)
        except (ValueError, TypeError):
            return footprints[0].fetched_at if footprints and footprints[0].fetched_at else None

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
