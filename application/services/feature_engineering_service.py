from __future__ import annotations

"""Implementación simple de ingeniería de características para scoring alternativo."""
from domain.interfaces.feature_engineering_service import IFeatureEngineeringService


class FeatureEngineeringService(IFeatureEngineeringService):
    def build_feature_vector(
        self,
        financials: list[dict] | None,
        reputation: dict | None,
        references: list[dict] | None,
        behavior: dict | None,
    ) -> dict:
        features: dict = {}
        if financials:
            latest = financials[0]
            sales = latest.get("sales") or latest.get("net_sales")
            cf = latest.get("operating_cash_flow") or latest.get("cash_flow")
            debt = latest.get("total_debt") or 0
            assets = latest.get("total_assets") or 1
            margin = latest.get("operating_margin") or latest.get("op_margin")
            if sales and cf is not None:
                features["cash_flow_stability"] = self._safe_ratio(cf, sales)
            if margin is not None:
                features["op_margin"] = (
                    max(0.0, min(1.0, float(margin)))
                    if margin <= 1
                    else min(1.0, margin / 100)
                )
            features["liquidity_ratio"] = self._safe_ratio(
                latest.get("current_assets"), latest.get("current_liabilities")
            )
            features["debt_ratio"] = self._safe_ratio(debt, assets)
            # volatilidad placeholder inversa a debt_ratio
            if "debt_ratio" in features:
                features["income_volatility_norm"] = max(
                    0.0, 1 - features["debt_ratio"]
                )
            if sales:
                features["sales_latest"] = float(sales)
        if reputation:
            features.update({k: v for k, v in reputation.items() if v is not None})
        if references:
            scores = [r.get("score", 0) for r in references if isinstance(r, dict)]
            if scores:
                features["references_avg_score"] = (
                    sum(scores) / len(scores) / 5.0
                )  # suponiendo score 0-5
        if behavior:
            features.update({k: v for k, v in behavior.items() if v is not None})
        return features

    def apply_imputation(self, features: dict) -> tuple[dict, list[str]]:
        filled = dict(features)
        missing = []
        defaults = {
            "cash_flow_stability": 0.5,
            "op_margin": 0.4,
            "liquidity_ratio": 0.5,
            "debt_ratio": 0.5,
            "income_volatility_norm": 0.5,
            "reputation_score": 0.5,
            "post_frequency_norm": 0.5,
            "review_count_norm": 0.5,
            "references_avg_score": 0.5,
            "on_time_payments_score": 0.6,
            "on_time_deliveries_score": 0.6,
            "scenario_income_plus_10": 0.5,
            "scenario_reputation_improved": 0.5,
        }
        for k, v in defaults.items():
            if k not in filled or filled[k] is None:
                filled[k] = v
                missing.append(k)
        # normalizar razones >1
        for key in ["liquidity_ratio", "debt_ratio"]:
            if key in filled and filled[key] is not None:
                try:
                    val = float(filled[key])
                except (ValueError, TypeError):
                    val = 0.0
                filled[key] = max(
                    0.0, min(1.0, val if key == "debt_ratio" else (val / 3))
                )
        return filled, missing

    def _safe_ratio(self, a, b) -> float:
        try:
            a = float(a)
            b = float(b)
            if b == 0:
                return 0.0
            val = a / b
            return max(0.0, min(1.0, val))
        except (TypeError, ValueError):
            return 0.0


__all__ = ["FeatureEngineeringService"]
