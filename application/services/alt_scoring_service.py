from __future__ import annotations
"""Servicio de scoring alternativo basado en matriz ponderada por dimensiones.
Mantiene transparencia y explicabilidad."""
from typing import Dict, List, Tuple
from domain.services.scoring_policy import (
    DEFAULT_DIM_WEIGHTS,
    THRESHOLDS,
    recommended_credit_limit,
)
from domain.interfaces.scoring_service import IScoringService

class AltScoringService(IScoringService):
    def __init__(self, dim_weights: Dict[str, float] | None = None):
        self.dim_weights = dim_weights or DEFAULT_DIM_WEIGHTS.copy()
        total = sum(self.dim_weights.values())
        if abs(total - 1.0) > 1e-6:
            raise ValueError("La suma de los pesos de dimensiones debe ser 1.0")
        self.dim_features = {
            "finanzas": ["cash_flow_stability", "op_margin", "liquidity_ratio", "debt_ratio", "income_volatility_norm"],
            "reputacion": ["reputation_score", "post_frequency_norm", "review_count_norm"],
            "referencias": ["references_avg_score"],
            "comportamiento": ["on_time_payments_score", "on_time_deliveries_score"],
            "escenarios": ["scenario_income_plus_10", "scenario_reputation_improved"],
        }
    def score(self, feature_vector: dict) -> dict:
        dimension_values: Dict[str, float] = {}
        driver_contrib: List[Tuple[str, float]] = []
        for dim, feats in self.dim_features.items():
            vals = [self._clip(feature_vector.get(f)) for f in feats if feature_vector.get(f) is not None]
            dimension_values[dim] = sum(vals) / len(vals) if vals else 0.0
            driver_contrib.append((dim, dimension_values[dim] * self.dim_weights.get(dim, 0.0)))
        final_score = sum(dimension_values[d] * self.dim_weights[d] for d in self.dim_weights)
        risk = THRESHOLDS.classify(final_score)
        annual_sales = feature_vector.get("sales_latest") or feature_vector.get("sales")
        credit_limit = recommended_credit_limit(annual_sales, final_score)
        driver_contrib.sort(key=lambda x: x[1], reverse=True)
        drivers = [{"dimension": d, "weighted_contribution": round(c, 4)} for d, c in driver_contrib]
        return {
            "score": round(final_score, 4),
            "risk_class": risk,
            "dimension_breakdown": {k: round(v, 4) for k, v in dimension_values.items()},
            "drivers": drivers,
            "recommended_credit_limit": credit_limit,
        }
    def _clip(self, v):
        try:
            f = float(v)
        except (TypeError, ValueError):
            return 0.0
        if f < 0:
            return 0.0
        if f > 1:
            return 1.0
        return f
