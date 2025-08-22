from __future__ import annotations

import datetime
from typing import List, Any, Dict


def _is_valid_ruc(ruc: str, logger) -> bool:  # noqa: C901 (se fracciona en helpers)
    if not _basic_shape(ruc, logger):
        return False
    provincia_ok = _validate_province(ruc, logger)
    establecimiento_ok = _validate_establishment(ruc, logger)
    if not (provincia_ok and establecimiento_ok):
        return False
    tercer = int(ruc[2])
    if tercer < 6:
        return _validate_persona_natural(ruc, logger)
    if tercer == 9:
        return _validate_mod11(ruc, 9, [4, 3, 2, 7, 6, 5, 4, 3, 2], logger)
    if tercer == 6:
        return _validate_mod11(ruc, 8, [3, 2, 7, 6, 5, 4, 3, 2], logger)
    logger.debug("[ruc.validate] tercer_digito_invalido=%s", tercer)
    return False


def _calculate_company_age(incorporation_date: str | None) -> float:
    """Calculate company age in years from incorporation date."""
    if not incorporation_date:
        return 0.0

    try:
        # Parse date in format YYYY-MM-DD
        if isinstance(incorporation_date, str):
            date_parts = incorporation_date.split("-")
            if len(date_parts) == 3:
                year, month, day = map(int, date_parts)
                inc_date = datetime.date(year, month, day)
                today = datetime.date.today()
                age_years = (today - inc_date).days / 365.25
                return max(0.0, age_years)
    except (ValueError, TypeError):
        pass

    return 0.0


def _assess_profile_completeness(comp_data: Dict[str, Any]) -> float:
    """Assess how complete the company profile is (0.0 to 1.0)."""
    required_fields = [
        "business_name",
        "legal_status",
        "company_type",
        "ciiu",
        "incorporation_date",
        "address",
        "representative",
    ]

    filled_count = 0
    for field in required_fields:
        value = comp_data.get(field)
        if value and str(value).strip() and str(value) not in ["-", "N/D", "None"]:
            filled_count += 1

    return filled_count / len(required_fields)


def _basic_shape(ruc: str, logger) -> bool:
    if not ruc or len(ruc) != 13 or not ruc.isdigit():
        logger.debug("[ruc.validate] formato_invalido")
        return False
    return True


def _validate_province(ruc: str, logger) -> bool:
    provincia = int(ruc[0:2])
    if 1 <= provincia <= 24:
        return True
    logger.debug("[ruc.validate] provincia_invalida=%s", provincia)
    return False


def _validate_establishment(ruc: str, logger) -> bool:
    if int(ruc[10:13]) != 0:
        return True
    logger.debug("[ruc.validate] establecimiento_000")
    return False


def _validate_persona_natural(ruc: str, logger) -> bool:
    cedula = ruc[0:10]
    suma = 0
    for idx, ch in enumerate(cedula[0:9]):
        val = int(ch)
        if idx % 2 == 0:
            val *= 2
            if val >= 10:
                val -= 9
        suma += val
    residuo = suma % 10
    verif = 0 if residuo == 0 else 10 - residuo
    if verif != int(cedula[9]):
        logger.debug(
            "[ruc.validate] cedula_check_fail suma=%s residuo=%s esperado=%s obtenido=%s",
            suma,
            residuo,
            verif,
            cedula[9],
        )
        return False
    return True


def _validate_mod11(ruc: str, check_pos: int, coefs: list[int], logger) -> bool:
    span = ruc[0:check_pos]
    total = sum(int(d) * c for d, c in zip(span, coefs))
    residuo = total % 11
    verif = 11 - residuo
    if verif in (11, 10):
        verif = 0
    ok = verif == int(ruc[check_pos])
    if not ok:
        logger.debug(
            "[ruc.validate] mod11_fail total=%s residuo=%s esperado=%s obtenido=%s",
            total,
            residuo,
            verif,
            ruc[check_pos],
        )
    return ok


async def enrich_company(
    logger, company_profile_uc, risk_scoring_service, ruc_regex, user_content: str
) -> List[str]:
    """Devuelve bloques de enriquecimiento (perfil + scoring) si detecta RUC válido.

    Se añade validación estricta antes de invocar fuentes externas para evitar
    llamadas innecesarias y reducir carga/latencia.
    """
    blocks: List[str] = []
    if not company_profile_uc:
        logger.debug("[enrich_company] company_profile_uc_not_configured")
        return blocks
    match = ruc_regex.search(user_content or "")
    if not match:
        logger.debug("[enrich_company] no_ruc_detected")
        return blocks
    ruc = match.group(1)
    if not _is_valid_ruc(ruc, logger):  # Validación previa
        logger.debug("[enrich_company] ruc_invalido ruc=%s", ruc)
        return blocks
    try:
        company_dto = await company_profile_uc.execute(ruc)
        comp = company_dto.model_dump()
        blocks.append(
            (
                f"[Perfil Empresa]\nRUC: {comp.get('tax_id')}\n"
                f"Razón social: {comp.get('business_name') or 'N/D'}\n"
                f"Estado: {comp.get('legal_status') or 'N/D'} | Tipo: {comp.get('company_type') or 'N/D'}\n"
                f"Sector/CIIU: {comp.get('ciiu') or 'N/D'}\n"
                f"Antigüedad (fecha constitución): {comp.get('incorporation_date') or 'N/D'}\n"
            )
        )
        # Create a comprehensive payload for risk scoring using available company data
        scoring_payload = {
            "company": {
                "tax_id": ruc,
                "business_name": comp.get("business_name"),
                "legal_status": comp.get("legal_status"),
                "company_type": comp.get("company_type"),
                "ciiu": comp.get("ciiu"),
                "incorporation_date": comp.get("incorporation_date"),
                "address": comp.get("address"),
                "representative": comp.get("representative"),
                # Derive some risk factors from basic company info
                "years_since_incorporation": _calculate_company_age(
                    comp.get("incorporation_date")
                ),
                "has_complete_profile": _assess_profile_completeness(comp),
                "legal_status_active": (comp.get("legal_status") or "").strip().upper()
                in {"ACTIVA", "ACTIVO"},
            }
        }

        # Add basic scoring factors based on available information
        company_age = _calculate_company_age(comp.get("incorporation_date"))
        profile_completeness = _assess_profile_completeness(comp)
        is_active = comp.get("legal_status", "").upper() in ["ACTIVA", "ACTIVO"]

        # Adjust base risk factors based on company characteristics
        age_factor = (
            min(1.0, company_age / 10.0) if company_age > 0 else 0.1
        )  # Normalize to 10 years max
        completeness_factor = profile_completeness
        status_factor = 0.8 if is_active else 0.2

        scoring_payload["financial_data"] = {
            "cash_flow_avg": 0.3
            + (age_factor * 0.4),  # Older companies get higher base score
            "debt_ratio": 0.6
            - (
                age_factor * 0.2
            ),  # Older companies assumed to have better debt management
            "income_variability": 0.4
            + (age_factor * 0.3),  # Older companies more stable
        }

        scoring_payload["digital_reputation"] = {
            "reviews_score": 0.3
            + (
                completeness_factor * 0.4
            ),  # More complete profiles get benefit of doubt
            "social_activity_score": 0.2 + (completeness_factor * 0.3),
        }

        scoring_payload["commercial_references"] = {
            "supplier_history_score": 0.3
            + (
                age_factor * 0.4
            ),  # Older companies likely have better supplier relationships
            "customer_recommendations_score": 0.2
            + (age_factor * 0.3)
            + (completeness_factor * 0.2),
        }

        scoring_payload["historical_behavior"] = {
            "payment_compliance_score": status_factor,  # Active status is strong indicator
            "on_time_delivery_score": 0.4
            + (age_factor * 0.3),  # Experience helps with delivery
        }

        scoring = risk_scoring_service.compute(scoring_payload)
        risk_score = float(scoring.get("final_score") or 0.0)
        risk_level = scoring.get("risk_level") or "desconocido"
        confidence_score = risk_score
        if confidence_score >= 0.80:
            confidence_level = "Alta"
        elif confidence_score >= 0.60:
            confidence_level = "Moderada"
        else:
            confidence_level = "Baja"
        logger.debug(
            "[enrich_company] ruc=%s risk_score=%.2f risk_level=%s",
            ruc,
            risk_score,
            risk_level,
        )
        blocks.append(
            (
                f"[Scoring Automático Inicial]\nScore de riesgo: {risk_score:.2f} ({risk_level})\n"
                f"Score de confianza: {confidence_score:.2f} (Confianza {confidence_level})\n"
                "Los valores se refinarán al incorporar datos financieros y operativos adicionales."
            )
        )
    except Exception as e:  # pragma: no cover
        blocks.append(f"[Aviso] Fallo al obtener perfil de empresa: {e}")
        logger.exception("[enrich_company] enrichment_error ruc=%s", ruc, exc_info=True)
    return blocks


__all__ = ["enrich_company"]
