"""Risk scoring service for Ecuadorian SMEs combining traditional and non-traditional data.

Implements weighted score computation, validation, normalization, missing data handling
and scenario simulation. All variable names kept in English. Explanations returned in Spanish.
"""

from __future__ import annotations

import hashlib
import json
import time
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

from application.services.risk_scoring.dto_adapter import structured_request_to_payload
from domain.interfaces.risk_scoring_service import IRiskScoringService
from dtos.request.risk.risk_scoring_structured import RiskScoringStructuredRequest

# Default weighting matrix (sum must be 1.0). Can be overridden at runtime
DEFAULT_WEIGHTS: Dict[str, float] = {
    # Basic Finance
    "cash_flow_avg": 0.20,
    "debt_ratio": 0.10,
    "income_variability": 0.10,
    # Digital Reputation
    "reviews_score": 0.10,
    "social_activity_score": 0.05,
    # Commercial References
    "supplier_history_score": 0.10,
    "customer_recommendations_score": 0.05,
    # Historical Behavior
    "payment_compliance_score": 0.15,
    "on_time_delivery_score": 0.05,
    # Simulations (base inputs act as present-state proxies, scenario variants handled separately)
    "scenario_income_plus_10": 0.05,
    "scenario_reputation_improved": 0.05,
}


EXPECTED_KEYS = list(DEFAULT_WEIGHTS.keys())

# Default imputation values (heuristic central tendencies)
DEFAULT_IMPUTATION_VALUES: Dict[str, float] = {
    "cash_flow_avg": 0.5,
    "debt_ratio": 0.5,
    "income_variability": 0.5,
    "reviews_score": 0.5,
    "social_activity_score": 0.4,
    "supplier_history_score": 0.5,
    "customer_recommendations_score": 0.5,
    "payment_compliance_score": 0.7,
    "on_time_delivery_score": 0.6,
    "scenario_income_plus_10": 0.5,
    "scenario_reputation_improved": 0.5,
}


@dataclass
class _CacheEntry:
    ts: float
    result: Dict[str, Any]


@dataclass
class WeightedDetail:
    variable: str
    weight: float
    value: float
    weighted_score: float


class RiskScoringService(IRiskScoringService):
    def __init__(
        self,
        weights: Dict[str, float] | None = None,
        # Removed external enrichment dependencies for simplicity
        impute_missing: bool = True,
        imputation_values: Optional[Dict[str, float]] = None,
        cache_enabled: bool = True,
        cache_ttl_seconds: int = 300,
        cache_max_items: int = 512,
    ):
        self.weights = weights.copy() if weights else DEFAULT_WEIGHTS.copy()
        self._validate_weights()
        # Enrichment dependencies removed
        self.impute_missing = impute_missing
        self.imputation_values = (
            DEFAULT_IMPUTATION_VALUES.copy()
            if imputation_values is None
            else {**DEFAULT_IMPUTATION_VALUES, **imputation_values}
        )
        self.cache_enabled = cache_enabled
        self.cache_ttl = cache_ttl_seconds
        self.cache_max = cache_max_items
        self._cache: Dict[str, _CacheEntry] = {}
        self._weights_checksum = self._compute_weights_checksum()

    # Public API -----------------------------------------------------------
    def compute(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        # Attempt cache lookup
        cache_key = self._make_cache_key(payload) if self.cache_enabled else None
        if cache_key:
            cached = self._cache_get(cache_key)
            if cached:
                return cached

        data, missing = self._extract_and_flatten(payload)
        imputed_vars: List[str] = []
        if missing:
            if not self.impute_missing:
                return {
                    "error": "Faltan variables requeridas",
                    "missing": missing,
                }
            # Try to extract company tax_id to allow deterministic, per-company imputation
            tax_id = None
            comp = payload.get("company") if isinstance(payload.get("company"), dict) else None
            if comp:
                tax_id = comp.get("tax_id") or comp.get("taxId")
            if not tax_id:
                tax_id = data.get("tax_id") or data.get("taxId")

            # Impute with slight deterministic variation per company to avoid identical defaults
            for m in missing:
                data[m] = self._impute_value(m, tax_id)
                imputed_vars.append(m)

        normalized = self._normalize_all(data)
        details, final_score = self._weighted_sum(normalized)
        risk_level = self._classify(final_score)
        interpretation = self._build_interpretation(details, final_score, risk_level)
        scenarios = self._simulate(normalized, base_score=final_score)
        result = {
            "company": payload.get("company", {}),
            "final_score": round(final_score, 4),
            "risk_level": risk_level,
            "interpretation": interpretation,
            "details": [d.__dict__ for d in details],
            "scenarios": scenarios,
            "imputation": {
                "applied": bool(imputed_vars),
                "variables": imputed_vars,
                "strategy": "heuristic_defaults" if imputed_vars else None,
            },
        }
        if cache_key:
            self._cache_put(cache_key, result)
        return result

    def compute_structured(
        self, structured: RiskScoringStructuredRequest
    ) -> Dict[str, Any]:
        """Convenience wrapper accepting the structured Pydantic request.

        Keeps backward compatibility by flattening into existing payload format.
        """
        flat = structured_request_to_payload(structured)
        return self.compute(flat)

    # Internal helpers -----------------------------------------------------
    def _extract_and_flatten(
        self, payload: Dict[str, Any]
    ) -> Tuple[Dict[str, float], List[str]]:
        flat: Dict[str, float] = {}
        missing: List[str] = []

        # Attempt to find each expected key anywhere in nested dicts
        def recursive_collect(d: Dict[str, Any]):
            for k, v in d.items():
                if isinstance(v, dict):
                    recursive_collect(v)
                else:
                    flat[k] = v

        recursive_collect(payload)
        for key in EXPECTED_KEYS:
            if key not in flat:
                missing.append(key)
        return flat, missing

    def _validate_weights(self):
        total = sum(self.weights.values())
        if abs(total - 1.0) > 1e-6:
            raise ValueError(f"Weights must sum to 1.0 (got {total})")
        unknown = set(self.weights.keys()) - set(EXPECTED_KEYS)
        if unknown:
            raise ValueError(f"Unknown weight keys: {unknown}")
        # Update checksum if weights change (manual override scenario)
        self._weights_checksum = self._compute_weights_checksum()

    def _impute_value(self, key: str, tax_id: Optional[str]) -> float:
        """Return imputed value for a missing key.

        If tax_id is provided, produce a deterministic small variation around the
        default imputation value based on a hash of tax_id+key. This ensures two
        different companies with identical missing inputs do not end up with
        identical imputed vectors.
        """
        base = float(self.imputation_values.get(key, 0.0))
        if not tax_id:
            return base
        # Create a deterministic pseudo-random offset in range [-0.08, +0.08]
        h = hashlib.sha256(f"{tax_id}:{key}".encode()).hexdigest()
        # take first 8 hex digits -> 32-bit integer
        num = int(h[:8], 16)
        # normalize to [0,1)
        frac = num / 0xFFFFFFFF
        offset = (frac - 0.5) * 0.16
        val = base + offset
        # clamp to [0,1]
        if val < 0.0:
            val = 0.0
        if val > 1.0:
            val = 1.0
        return round(val, 4)

    # ---------------- Cache helpers ----------------
    def _compute_weights_checksum(self) -> str:
        blob = json.dumps(self.weights, sort_keys=True)
        return hashlib.sha256(blob.encode()).hexdigest()[:12]

    def _make_cache_key(self, payload: Dict[str, Any]) -> str:
        # Extract only relevant scalar inputs (EXPECTED_KEYS) ignoring enrichment metadata
        flat, _ = self._extract_and_flatten(payload)
        subset = {k: flat.get(k) for k in EXPECTED_KEYS}
        # Try to include company tax_id when available so cache is scoped per-company.
        tax_id = None
        comp = payload.get("company") if isinstance(payload.get("company"), dict) else None
        if comp:
            tax_id = comp.get("tax_id") or comp.get("taxId")
        # Fallback: maybe tax_id was flattened into top-level keys
        if not tax_id:
            tax_id = flat.get("tax_id") or flat.get("taxId")

        blob = json.dumps({"tax_id": tax_id, **subset}, sort_keys=True, ensure_ascii=False)
        h = hashlib.sha256(blob.encode()).hexdigest()[:20]
        return f"w:{self._weights_checksum}:t:{tax_id}:p:{h}"

    def _cache_get(self, key: str) -> Optional[Dict[str, Any]]:
        entry = self._cache.get(key)
        if not entry:
            return None
        if (time.time() - entry.ts) > self.cache_ttl:
            self._cache.pop(key, None)
            return None
        return entry.result

    def _cache_put(self, key: str, result: Dict[str, Any]) -> None:
        # Evict oldest if size reached
        if len(self._cache) >= self.cache_max:
            # simple O(n) eviction of oldest
            oldest_key = min(self._cache.items(), key=lambda kv: kv[1].ts)[0]
            self._cache.pop(oldest_key, None)
        self._cache[key] = _CacheEntry(ts=time.time(), result=result)

    def _normalize_value(self, value: Any) -> float:
        if value is None:
            return 0.0
        # If percentage above 1 but <=100 assume percent
        try:
            v = float(value)
        except (TypeError, ValueError):
            return 0.0
        if v < 0:
            v = 0.0
        if v > 1.0 and v <= 100.0:
            v = v / 100.0
        return max(0.0, min(1.0, v))

    def _normalize_all(self, data: Dict[str, Any]) -> Dict[str, float]:
        return {
            k: self._normalize_value(val)
            for k, val in data.items()
            if k in self.weights
        }

    def _weighted_sum(
        self, data: Dict[str, float]
    ) -> Tuple[List[WeightedDetail], float]:
        details: List[WeightedDetail] = []
        total = 0.0
        for key, weight in self.weights.items():
            value = data.get(key, 0.0)
            w_score = value * weight
            total += w_score
            details.append(
                WeightedDetail(
                    variable=self._human_name(key),
                    weight=round(weight, 4),
                    value=round(value, 4),
                    weighted_score=round(w_score, 4),
                )
            )
        return details, total

    def _classify(self, score: float) -> str:
        if score >= 0.80:
            return "Riesgo Bajo"
        if score >= 0.60:
            return "Riesgo Medio"
        return "Riesgo Alto"

    def _build_interpretation(
        self, details: List[WeightedDetail], score: float, risk_level: str
    ) -> str:
        # Identify top strengths and weaknesses (by weight*value contributions)
        sorted_by_contrib = sorted(
            details, key=lambda d: d.weighted_score, reverse=True
        )
        strengths = [
            d.variable for d in sorted_by_contrib[:3] if d.weighted_score > 0.05
        ]
        weaknesses = [d.variable for d in sorted_by_contrib[-3:] if d.value < 0.6]
        parts: List[str] = []
        parts.append(
            f"El puntaje final es {score:.2f} lo que ubica a la empresa en categoría {risk_level}."
        )
        if strengths:
            parts.append("Fortalezas clave: " + ", ".join(strengths) + ".")
        if weaknesses:
            parts.append("Áreas a mejorar: " + ", ".join(weaknesses) + ".")
        if not weaknesses:
            parts.append(
                "No se identifican debilidades críticas inmediatas dado el conjunto de datos proporcionado."
            )
        return " ".join(parts)

    def _simulate(
        self, normalized: Dict[str, float], base_score: float
    ) -> List[Dict[str, Any]]:
        simulations: List[Tuple[str, Dict[str, float]]] = []
        # Scenario: improve income variability by +0.05 capped at 1
        scen_income = normalized.copy()
        scen_income["income_variability"] = min(
            1.0, scen_income.get("income_variability", 0) + 0.05
        )
        simulations.append(("Incremento del 10% en ingresos", scen_income))
        # Scenario: improve digital reputation variables by +0.1
        scen_rep = normalized.copy()
        for k in ["reviews_score", "social_activity_score"]:
            scen_rep[k] = min(1.0, scen_rep.get(k, 0) + 0.1)
        simulations.append(("Mejora en reputación digital", scen_rep))
        results = []
        for name, scen_data in simulations:
            _, score = self._weighted_sum(scen_data)
            level = self._classify(score)
            impact = self._scenario_impact_text(base_score, score, level)
            results.append(
                {
                    "name": name,
                    "new_score": round(score, 4),
                    "new_risk_level": level,
                    "impact": impact,
                }
            )
        return results

    def _scenario_impact_text(self, base: float, new: float, level: str) -> str:
        delta = new - base
        if abs(delta) < 0.005:
            return "Impacto marginal respecto al puntaje original."
        direction = "mejora" if delta > 0 else "deterioro"
        return f"{direction.capitalize()} de {delta:.2f} puntos; mantiene clasificación {level}."

    def _human_name(self, key: str) -> str:
        mapping = {
            "cash_flow_avg": "Flujo de caja promedio",
            "debt_ratio": "Nivel de endeudamiento",
            "income_variability": "Variabilidad en ingresos",
            "reviews_score": "Reseñas en plataformas",
            "social_activity_score": "Actividad en redes sociales",
            "supplier_history_score": "Historial con proveedores",
            "customer_recommendations_score": "Recomendaciones de clientes",
            "payment_compliance_score": "Cumplimiento en pagos",
            "on_time_delivery_score": "Entregas a tiempo",
            "scenario_income_plus_10": "Escenario +10% ingresos (base)",
            "scenario_reputation_improved": "Escenario mejora reputación (base)",
        }
        return mapping.get(key, key)
