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
    if tool is None:
        def _fallback(args: Dict[str, Any]):  # type: ignore
            payload: Dict[str, Any] = {"company": args.get("company")}
            for sec in (
                "financial_data",
                "digital_reputation",
                "commercial_references",
                "historical_behavior",
                "simulations",
            ):
                section = args.get(sec)
                if isinstance(section, dict):
                    payload.update({k: v for k, v in section.items() if v is not None})
            raw = risk_service.compute(payload)
            fin = args.get("financial_data") or {}
            annual_sales = fin.get("annual_sales") if isinstance(fin, dict) else None
            limit = recommended_credit_limit(annual_sales, raw.get("final_score") or 0.0)
            return {**raw, "recommended_credit_limit": limit}

        _fallback.name = "analyze_sme_credit"  # type: ignore[attr-defined]
        _fallback.args_schema = CreditAnalysisInput  # type: ignore[attr-defined]
        return _fallback  # type: ignore

    @tool("analyze_sme_credit", args_schema=CreditAnalysisInput)
    async def _analyze_sme_credit(
        company: _Company,
        financial_data: Optional[_Financials] = None,
        digital_reputation: Optional[_DigitalRep] = None,
        commercial_references: Optional[_CommercialRefs] = None,
        historical_behavior: Optional[_Behavior] = None,
        simulations: Optional[_SimInputs] = None,
    ):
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

    if tool is None:
        def _fallback(base_vector: Dict[str, float], deltas: Dict[str, float], annual_sales: Optional[float] = None):  # type: ignore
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

        _fallback.name = "simulate_credit_scenario"  # type: ignore[attr-defined]
        _fallback.args_schema = ScenarioSimInput  # type: ignore[attr-defined]
        return _fallback  # type: ignore

    @tool("simulate_credit_scenario", args_schema=ScenarioSimInput)
    async def _simulate_credit_scenario(
        base_vector: Dict[str, float],
        deltas: Dict[str, float],
        annual_sales: Optional[float] = None,
    ):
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

