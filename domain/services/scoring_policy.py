from __future__ import annotations
"""Política de scoring: pesos y umbrales separados para fácil ajuste."""
from dataclasses import dataclass
from typing import Dict

DEFAULT_DIM_WEIGHTS: Dict[str, float] = {
    "finanzas": 0.45,
    "reputacion": 0.18,
    "referencias": 0.12,
    "comportamiento": 0.20,
    "escenarios": 0.05,
}

def _validate(weights: Dict[str, float]):
    total = sum(weights.values())
    if abs(total - 1.0) > 1e-6:
        raise ValueError("La suma de pesos debe ser 1.0")
_validate(DEFAULT_DIM_WEIGHTS)

@dataclass
class RiskThresholds:
    low: float = 0.80
    medium: float = 0.60
    def classify(self, score: float) -> str:
        if score >= self.low:
            return "Bajo"
        if score >= self.medium:
            return "Medio"
        return "Alto"

THRESHOLDS = RiskThresholds()

def recommended_credit_limit(annual_sales: float | None, score: float) -> float:
    if annual_sales and annual_sales > 0:
        return round(annual_sales * 0.15 * score, 2)
    return round(10000 * score, 2)
