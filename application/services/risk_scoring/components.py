"""Composable building blocks for RiskScoringService.

Separated to keep original service lean and enable isolated testing.
"""

from __future__ import annotations

import hashlib
import json
import time
from dataclasses import dataclass
from typing import Any, Dict, List, Tuple


@dataclass
class WeightedDetail:  # pragma: no cover - simple struct
    variable: str
    weight: float
    value: float
    weighted_score: float


class WeightValidator:
    def __init__(self, weights: Dict[str, float], expected: List[str]):
        self.weights = weights
        self.expected = expected
        self.validate()

    def validate(self):
        total = sum(self.weights.values())
        if abs(total - 1.0) > 1e-6:
            raise ValueError(f"Weights must sum to 1.0 (got {total})")
        unknown = set(self.weights) - set(self.expected)
        if unknown:
            raise ValueError(f"Unknown weight keys: {unknown}")

    def checksum(self) -> str:
        blob = json.dumps(self.weights, sort_keys=True)
        return hashlib.sha256(blob.encode()).hexdigest()[:12]


class Normalizer:
    def normalize_value(self, value: Any) -> float:
        if value is None:
            return 0.0
        try:
            v = float(value)
        except (TypeError, ValueError):
            return 0.0
        if v < 0:
            v = 0.0
        if v > 1.0 and v <= 100.0:
            v = v / 100.0
        return max(0.0, min(1.0, v))

    def normalize_all(
        self, data: Dict[str, Any], allowed_keys: List[str]
    ) -> Dict[str, float]:
        return {
            k: self.normalize_value(v) for k, v in data.items() if k in allowed_keys
        }


class WeightedAggregator:
    def __init__(self, weights: Dict[str, float]):
        self.weights = weights

    def aggregate(
        self, data: Dict[str, float], human_name_callback
    ) -> Tuple[List[WeightedDetail], float]:
        details: List[WeightedDetail] = []
        total = 0.0
        for key, w in self.weights.items():
            value = data.get(key, 0.0)
            score = value * w
            total += score
            details.append(
                WeightedDetail(
                    variable=human_name_callback(key),
                    weight=round(w, 4),
                    value=round(value, 4),
                    weighted_score=round(score, 4),
                )
            )
        return details, total


class ScenarioSimulator:
    def __init__(self, aggregator: WeightedAggregator, classifier_callback):
        self.aggregator = aggregator
        self.classify = classifier_callback

    def simulate(
        self, normalized: Dict[str, float], base_score: float
    ) -> List[Dict[str, Any]]:
        scenarios = []
        # Scenario 1: income variability +0.05
        s1 = normalized.copy()
        s1["income_variability"] = min(1.0, s1.get("income_variability", 0) + 0.05)
        scenarios.append(("Incremento del 10% en ingresos", s1))
        # Scenario 2 reputation +0.1
        s2 = normalized.copy()
        for k in ["reviews_score", "social_activity_score"]:
            s2[k] = min(1.0, s2.get(k, 0) + 0.1)
        scenarios.append(("Mejora en reputación digital", s2))
        results = []
        for name, scen in scenarios:
            _, score = self.aggregator.aggregate(scen, lambda k: k)
            level = self.classify(score)
            delta = score - base_score
            if abs(delta) < 0.005:
                impact = "Impacto marginal respecto al puntaje original."
            else:
                direction = "mejora" if delta > 0 else "deterioro"
                impact = f"{direction.capitalize()} de {delta:.2f} puntos; mantiene clasificación {level}."
            results.append(
                {
                    "name": name,
                    "new_score": round(score, 4),
                    "new_risk_level": level,
                    "impact": impact,
                }
            )
        return results


class SimpleTTLCache:
    def __init__(self, ttl: int, max_items: int):
        self.ttl = ttl
        self.max = max_items
        self._store: Dict[str, tuple[float, Dict[str, Any]]] = {}

    def get(self, key: str) -> Dict[str, Any] | None:
        ent = self._store.get(key)
        if not ent:
            return None
        ts, value = ent
        if (time.time() - ts) > self.ttl:
            self._store.pop(key, None)
            return None
        return value

    def put(self, key: str, value: Dict[str, Any]):
        if len(self._store) >= self.max:
            # evict oldest
            oldest = min(self._store.items(), key=lambda kv: kv[1][0])[0]
            self._store.pop(oldest, None)
        self._store[key] = (time.time(), value)
