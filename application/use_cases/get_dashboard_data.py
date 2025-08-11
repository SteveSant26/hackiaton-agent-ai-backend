from __future__ import annotations
"""GetDashboardDataUseCase

Compone datos para el dashboard: último score, últimos estados financieros, resumen de contribuciones y faltantes.
Para MVP no calcula comparativos sectoriales reales: deja placeholders para futura extensión.
"""
from application.use_cases.base_use_case import BaseUseCase
from domain.repositories.score_repository import IScoreRepository
from domain.repositories.financial_statement_repository import IFinancialStatementRepository
from domain.repositories.company_repository import ICompanyRepository
from application.services.risk_scoring_service import RiskScoringService


class GetDashboardDataUseCase(BaseUseCase[str, dict]):
    def __init__(
        self,
        score_repo: IScoreRepository,
        fin_repo: IFinancialStatementRepository,
        company_repo: ICompanyRepository,
        risk_scoring_service: RiskScoringService | None = None,
    ):
        super().__init__()
        self.score_repo = score_repo
        self.fin_repo = fin_repo
        self.company_repo = company_repo
        self._risk_scoring_service = risk_scoring_service  # opcional (para on-the-fly)

    async def execute(self, tax_id: str, *, recalc: bool = False) -> dict:
        if not tax_id:
            raise ValueError("tax_id requerido")
        company = await self.company_repo.get_by_id(tax_id)  # type: ignore[attr-defined]
        # Salvaguarda: si nos pasaron por error un objeto Depends, ignorar scoring dinámico
        if self._risk_scoring_service is not None and not hasattr(self._risk_scoring_service, "compute"):
            self._risk_scoring_service = None  # type: ignore
        last_score = None if recalc else await self.score_repo.get_last_for_company(tax_id)
        financials = await self.fin_repo.get_latest(tax_id, limit=2)

        if last_score:
            return self._response_from_persisted(company, last_score, financials)

        # No persisted score: intentar cálculo estricto
        if not self._risk_scoring_service:
            return self._empty_response(company, financials, score_source=None)
        raw, _ = self._compute_strict(financials, tax_id)
        if "error" in raw:
            return self._incomplete_response(company, financials, raw)
        return self._response_from_raw(company, financials, raw)

    # --- Helper builders -------------------------------------------------
    def _build_base_payload(self, financials, tax_id: str) -> dict:
        latest_fin = financials[0] if financials else None
        payload: dict = {"company": {"tax_id": tax_id}}
        if latest_fin:
            fin_data = latest_fin.model_dump()
            cf = fin_data.get("cash_flow")
            if cf is not None:
                payload["cash_flow_avg"] = cf
            dr = fin_data.get("debt_ratio")
            if dr is not None:
                payload["debt_ratio"] = dr
            iv = fin_data.get("income_volatility")
            if iv is not None:
                payload["income_variability"] = iv
        return payload

    def _compute_strict(self, financials, tax_id: str):  # -> tuple[dict, dict]
        payload = self._build_base_payload(financials, tax_id)
        raw = self._risk_scoring_service.compute(payload)  # type: ignore[union-attr]
        return raw, payload

    def _response_from_persisted(self, company, last_score, financials):
        score_payload = last_score.model_dump()
        contributions = [
            {"dimension": dim, "value": val}
            for dim, val in score_payload.get("dimension_breakdown", {}).items()
        ]
        return {
            "company": company.model_dump() if company else {"tax_id": last_score.tax_id},
            "score": score_payload,
            "score_source": "persisted",
            "financials": [f.model_dump() for f in financials],
            "contributions": contributions,
            "sector_comparison": None,
            "missing_data": score_payload.get("missing_variables", []),
            "imputation": None,
            "scenarios": [],
        }

    def _response_from_raw(self, company, financials, raw: dict):
        score_payload = {
            "id": "on_the_fly",
            "tax_id": company.tax_id if company else raw.get("company", {}).get("tax_id"),
            "application_id": "n/a",
            "score": raw.get("final_score"),
            "risk_class": raw.get("risk_level"),
            "recommended_credit_limit": _derive_credit_limit(raw.get("final_score")),
            "dimension_breakdown": {d["variable"]: d["weighted_score"] for d in raw.get("details", [])},
            "driver_contributions": [],
            "missing_variables": raw.get("imputation", {}).get("variables", []),
        }
        contributions = [
            {"dimension": dim, "value": val}
            for dim, val in score_payload["dimension_breakdown"].items()
        ]
        return {
            "company": company.model_dump() if company else score_payload.get("company", {"tax_id": score_payload["tax_id"]}),
            "score": score_payload,
            "score_source": "on_the_fly",
            "financials": [f.model_dump() for f in financials],
            "contributions": contributions,
            "sector_comparison": None,
            "missing_data": score_payload.get("missing_variables", []),
            "imputation": raw.get("imputation"),
            "scenarios": raw.get("scenarios", []),
        }

    def _incomplete_response(self, company, financials, raw: dict):
        return {
            "company": company.model_dump() if company else {"tax_id": raw.get("company", {}).get("tax_id")},
            "score": None,
            "score_source": "incomplete",
            "financials": [f.model_dump() for f in financials],
            "contributions": [],
            "sector_comparison": None,
            "missing_data": raw.get("missing", []),
            "imputation": {"error": raw.get("error"), "missing": raw.get("missing", [])},
            "scenarios": [],
        }

    def _empty_response(self, company, financials, score_source):
        return {
            "company": company.model_dump() if company else {"tax_id": None},
            "score": None,
            "score_source": score_source,
            "financials": [f.model_dump() for f in financials],
            "contributions": [],
            "sector_comparison": None,
            "missing_data": [],
            "imputation": None,
            "scenarios": [],
        }


def _derive_credit_limit(score: float | None) -> float:
    if score is None:
        return 0.0
    # Regla heurística simple: límite = score normalizado * 100k USD
    return round(float(score) * 100_000, 2)


__all__ = ["GetDashboardDataUseCase"]
