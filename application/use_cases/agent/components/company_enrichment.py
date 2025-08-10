from __future__ import annotations

from typing import List


async def enrich_company(
    logger, company_profile_uc, risk_scoring_service, ruc_regex, user_content: str
) -> List[str]:
    """Devuelve bloques de enriquecimiento (perfil + scoring) si detecta RUC."""
    blocks: List[str] = []
    if not company_profile_uc:
        logger.debug("[enrich_company] company_profile_uc_not_configured")
        return blocks
    match = ruc_regex.search(user_content or "")
    if not match:
        logger.debug("[enrich_company] no_ruc_detected")
        return blocks
    ruc = match.group(1)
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
