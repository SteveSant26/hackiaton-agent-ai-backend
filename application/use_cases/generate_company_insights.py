from __future__ import annotations
"""Use case: generar insights narrativos y crediticios vía LLM.

Recibe un payload estructurado (company, score, financials, contributions, scenarios opcionales) y devuelve
un dict con claves bien definidas. Maneja fallback si el modelo falla devolviendo None o mensajes mínimos.
"""
import json
from typing import Any, Dict

from application.use_cases.base_use_case import BaseUseCase
from domain.interfaces.llm import IChatLLMFactory

# Prompt base (breve para controlar costos). Se construye luego con datos dinámicos.
_BASE_SYSTEM = (
    "Eres un analista senior de riesgo crediticio y market intelligence en Ecuador con enfoque LATAM. "
    "Tu objetivo es producir un briefing accionable y profundo, evitando jerga innecesaria, en español neutro. "
    "Debes evaluar solidez financiera, perfil de riesgo, reputación, señales tempranas y oportunidades de mejora. "
    "Responde SIEMPRE con JSON válido (UTF-8) sin comentarios ni texto extra antes o después. Claves obligatorias: "
    "narrative, risk_summary, reputation, credit_recommendation, key_factors, warnings, suggested_actions, "
    "opportunity_zones, early_alerts, data_quality_flags. "
    "Estructura: key_factors, warnings, suggested_actions, opportunity_zones, early_alerts, data_quality_flags son listas de strings. "
    "credit_recommendation debe describir límite recomendado y racional abreviado. narrative es máximo 1200 caracteres. "
    "Si faltan datos, señala incertidumbre específica en data_quality_flags sin inventar números."
)

class GenerateCompanyInsightsUseCase(BaseUseCase[Dict[str, Any], Dict[str, Any] | None]):
    def __init__(self, llm_factory: IChatLLMFactory, model: str = "llama-3.1-8b-instant", temperature: float = 0.2, debug: bool = False):
        super().__init__()
        self._factory = llm_factory
        self._model = model
        self._temperature = temperature
        self._debug = debug

    async def execute(self, dashboard_payload: Dict[str, Any]) -> Dict[str, Any] | None:  # type: ignore[override]
        llm = self._factory.create(model=self._model, temperature=self._temperature)
        # Reducir datos innecesarios para prompt
        company = dashboard_payload.get("company", {})
        score = dashboard_payload.get("score") or {}
        scenarios = dashboard_payload.get("scenarios", [])  # no truncar para mayor contexto
        contributions = dashboard_payload.get("contributions", [])
        financials = dashboard_payload.get("financials", [])
        # Construir user content
        user_obj = {
            "company_summary": {
                "tax_id": company.get("tax_id"),
                "business_name": company.get("business_name"),
                "legal_status": company.get("legal_status"),
                "ciiu": company.get("ciiu"),
                "company_type": company.get("company_type"),
                "fetched_at": company.get("fetched_at"),
            },
            "score": {
                "score": score.get("score"),
                "risk_class": score.get("risk_class"),
                "recommended_credit_limit": score.get("recommended_credit_limit"),
            },
            "top_contributions": contributions,
            "recent_financials": financials,
            "scenarios": scenarios,
        }
        messages = [
            {"role": "system", "content": _BASE_SYSTEM},
            {
                "role": "user",
                "content": (
                    "Analiza el siguiente contexto JSON y genera el JSON de salida requerido. "
                    "No inventes datos financieros faltantes; si falta algo, enfócalo como incertidumbre.\nContexto:\n" + json.dumps(user_obj, ensure_ascii=False)
                ),
            },
        ]
        try:
            resp = llm.invoke(messages)  # tipo SupportsContent
            raw = getattr(resp, "content", None)
            if not raw:
                return None
            # Si el modelo devuelve bloques de texto extra, intentar extraer JSON
            text = raw if isinstance(raw, str) else str(raw)
            json_str = _extract_json(text)
            data = json.loads(json_str)
            # Validación mínima
            for k, default in [
                ("narrative", ""),
                ("risk_summary", ""),
                ("reputation", ""),
                ("credit_recommendation", ""),
                ("key_factors", []),
                ("warnings", []),
                ("suggested_actions", []),
                ("opportunity_zones", []),
                ("early_alerts", []),
                ("data_quality_flags", []),
            ]:
                data.setdefault(k, default)
            if self._debug:
                data["raw_model"] = {"raw": text[:4000]}
            return data
        except Exception:  # pragma: no cover (robusto en runtime)
            return None


def _extract_json(text: str) -> str:
    """Extrae el primer objeto JSON válido de un string; si falla, retorna dict fallback."""
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end != -1 and end > start:
        candidate = text[start : end + 1]
        try:
            json.loads(candidate)
            return candidate
        except Exception:
            pass
    # fallback mínimo
    return (
        '{"narrative":"No se pudo generar análisis.","risk_summary":"","reputation":"","credit_recommendation":"","key_factors":[],"warnings":["LLM error"],"suggested_actions":[],"opportunity_zones":[],"early_alerts":[],"data_quality_flags":["fallback-json"]}'
    )


__all__ = ["GenerateCompanyInsightsUseCase"]
