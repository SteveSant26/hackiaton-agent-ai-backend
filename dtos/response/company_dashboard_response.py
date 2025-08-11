from __future__ import annotations

"""Company dashboard enriched response DTO.

Incluye:
- Datos básicos de la empresa
- Último score o score alternativo calculado on-the-fly
- Desglose de contribuciones/dimensiones
- Escenarios simulados (what-if)
- Comparativo sectorial (placeholder)
- Lista de datos faltantes
- Insights generados por LLM (narrativa, reputación, riesgos, acciones)
"""

from typing import Any, Dict, List, TypedDict, Optional


class DashboardScoreDTO(TypedDict, total=False):
    id: str
    tax_id: str
    score: float
    risk_class: str
    recommended_credit_limit: float
    dimension_breakdown: Dict[str, float]
    driver_contributions: List[Dict[str, Any]]
    missing_variables: List[str]


class ScenarioResultDTO(TypedDict):
    name: str
    new_score: float
    new_risk_level: str
    impact: str


class LLMInsightsDTO(TypedDict, total=False):
    narrative: str
    risk_summary: str
    reputation: str
    credit_recommendation: str
    key_factors: List[str]
    warnings: List[str]
    suggested_actions: List[str]
    raw_model: Optional[Dict[str, Any]]  # solo debugging opcional


class CompanyDashboardResponseDTO(TypedDict):
    company: Dict[str, Any]
    score: DashboardScoreDTO | None
    financials: List[Dict[str, Any]]
    contributions: List[Dict[str, Any]]
    sector_comparison: Any  # placeholder
    missing_data: List[str]
    scenarios: List[ScenarioResultDTO]
    llm_insights: LLMInsightsDTO | None


__all__ = [
    "CompanyDashboardResponseDTO",
    "LLMInsightsDTO",
    "ScenarioResultDTO",
    "DashboardScoreDTO",
]
