from __future__ import annotations

from typing import Any, Dict, Optional

from pydantic import BaseModel, Field
from langchain_core.tools import tool  # type: ignore

from application.services.risk_scoring_service import RiskScoringService
from application.services.alt_scoring_service import AltScoringService
from domain.services.scoring_policy import recommended_credit_limit


class _Company(BaseModel):
    tax_id: str = Field(..., min_length=10, max_length=20)
    business_name: Optional[str] = None


class _Financials(BaseModel):
    cash_flow_avg: Optional[float] = None
    debt_ratio: Optional[float] = None
    income_variability: Optional[float] = None
    annual_sales: Optional[float] = None


class _DigitalRep(BaseModel):
    reviews_score: Optional[float] = None
    social_activity_score: Optional[float] = None


class _CommercialRefs(BaseModel):
    supplier_history_score: Optional[float] = None
    customer_recommendations_score: Optional[float] = None


class _Behavior(BaseModel):
    payment_compliance_score: Optional[float] = None
    on_time_delivery_score: Optional[float] = None


class _SimInputs(BaseModel):
    scenario_income_plus_10: Optional[float] = None
    scenario_reputation_improved: Optional[float] = None


class CreditAnalysisInput(BaseModel):
    company: _Company
    financial_data: Optional[_Financials] = None
    digital_reputation: Optional[_DigitalRep] = None
    commercial_references: Optional[_CommercialRefs] = None
    historical_behavior: Optional[_Behavior] = None
    simulations: Optional[_SimInputs] = None


def _merge_section(payload: Dict[str, Any], section: Optional[BaseModel]) -> None:
    if not section:
        return
    for k, v in section.model_dump().items():
        if v is not None:
            payload[k] = v


def _apply_deltas(base: Dict[str, float], deltas: Dict[str, float]) -> Dict[str, float]:
    out = dict(base)
    for k, v in (deltas or {}).items():
        if k in out and isinstance(v, (int, float)):
            nv = out[k] + float(v)
            if nv < 0:
                nv = 0.0
            elif nv > 1:
                nv = 1.0
            out[k] = nv
    return out


def build_credit_analysis_tool(risk_service: RiskScoringService):
    @tool("analyze_sme_credit", args_schema=CreditAnalysisInput)
    async def _analyze_sme_credit(
        company: _Company,
        financial_data: Optional[_Financials] = None,
        digital_reputation: Optional[_DigitalRep] = None,
        commercial_references: Optional[_CommercialRefs] = None,
        historical_behavior: Optional[_Behavior] = None,
        simulations: Optional[_SimInputs] = None,
    ):
        """Analiza el riesgo crediticio de una PyME y calcula el límite de crédito recomendado.
        
        Esta herramienta evalúa múltiples dimensiones de riesgo incluyendo datos financieros,
        reputación digital, referencias comerciales y comportamiento histórico para generar
        un puntaje de riesgo y límite de crédito recomendado.
        """
        payload: Dict[str, Any] = {"company": company.model_dump()}
        _merge_section(payload, financial_data)
        _merge_section(payload, digital_reputation)
        _merge_section(payload, commercial_references)
        _merge_section(payload, historical_behavior)
        _merge_section(payload, simulations)
        raw = risk_service.compute(payload)
        annual_sales = (financial_data.annual_sales if financial_data else None)
        limit = recommended_credit_limit(annual_sales, raw.get("final_score") or 0.0)
        return {**raw, "recommended_credit_limit": limit}

    return _analyze_sme_credit


class ScenarioSimInput(BaseModel):
    base_vector: Dict[str, float] = Field(default_factory=dict)
    deltas: Dict[str, float] = Field(default_factory=dict)
    annual_sales: Optional[float] = None


def build_credit_scenario_tool():
    scorer = AltScoringService()

    @tool("simulate_credit_scenario", args_schema=ScenarioSimInput)
    async def _simulate_credit_scenario(
        base_vector: Dict[str, float],
        deltas: Dict[str, float],
        annual_sales: Optional[float] = None,
    ):
        """Simula diferentes escenarios crediticios aplicando cambios a las métricas base.
        
        Esta herramienta permite evaluar cómo cambios en las métricas de riesgo 
        (mejoras en reputación, incrementos de ingresos, etc.) afectarían el 
        puntaje crediticio y límite recomendado de una empresa.
        """
        scenario_vector = _apply_deltas(base_vector, deltas)
        base = scorer.score(base_vector)
        new = scorer.score(scenario_vector)
        limit = recommended_credit_limit(annual_sales, new.get("score") or 0.0)
        return {
            "new_score": new.get("score"),
            "new_risk_class": new.get("risk_class"),
            "score_delta": (new.get("score") or 0.0) - (base.get("score") or 0.0),
            "recommended_credit_limit": limit,
            "dimension_breakdown": new.get("dimension_breakdown"),
            "drivers": new.get("drivers"),
        }

    return _simulate_credit_scenario


CREDIT_TOOL_META = {
    "name": "analyze_sme_credit",
    "purpose": "Analizar puntaje de riesgo y límite recomendado para PyME",
    "input_schema": CreditAnalysisInput.model_json_schema(),
}

__all__ = [
    "build_credit_analysis_tool",
    "build_credit_scenario_tool",
    "CREDIT_TOOL_META",
    "CreditAnalysisInput",
    "ScenarioSimInput",
]

