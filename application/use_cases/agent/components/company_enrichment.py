from __future__ import annotations

from typing import List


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
        scoring = risk_scoring_service.compute({"company": {"tax_id": ruc}})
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
