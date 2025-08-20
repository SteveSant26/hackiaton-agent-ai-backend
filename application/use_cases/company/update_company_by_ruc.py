from __future__ import annotations

from typing import Optional

from application.mixins.dto_mapper_mixin import EntityToDTOMapper
from application.use_cases.base_use_case import BaseUseCase
from domain.entities.company import CompanyAdditionalInfo, CompanyEntity
from domain.repositories.company_repository import ICompanyRepository
from dtos.response.company.company_response_dto import CompanyResponseDTO


class UpdateCompanyByRucUseCase(
    BaseUseCase[tuple[str, dict], CompanyResponseDTO]
):
    """Actualiza (o crea si no existe) una empresa por RUC con datos provistos por el usuario.

    Contrato:
    - input: (ruc, payload_dict) con campos opcionales de CompanyEntity y/o additional.
    - output: CompanyResponseDTO resultante tras persistir.
    """

    def __init__(
        self, company_repo: ICompanyRepository, company_mapper: EntityToDTOMapper
    ) -> None:
        super().__init__()
        self.company_repo = company_repo
        self.company_mapper = company_mapper

    async def execute(self, ruc: str, payload: dict) -> CompanyResponseDTO:  # type: ignore[override]
        # Recuperar existente si hay
        existing = await self.company_repo.get_by_id(ruc)

        # Construir entidad combinando existente + overrides del usuario
        def _get(field: str, default=None):
            return payload.get(field, getattr(existing, field, default) if existing else default)

        additional_raw: Optional[dict] = payload.get("additional")
        additional_obj = None
        if isinstance(additional_raw, dict):
            try:
                additional_obj = CompanyAdditionalInfo(**additional_raw)
            except Exception:
                additional_obj = None

        entity = CompanyEntity(
            tax_id=ruc,
            business_name=str(_get("business_name", "") or ""),
            legal_status=_get("legal_status"),
            ciiu=_get("ciiu"),
            company_type=_get("company_type"),
            incorporation_date=_get("incorporation_date"),
            address=_get("address"),
            representatives=_get("representatives", []) or [],
            representative=_get("representative"),
            source_url=_get("source_url"),
            additional=additional_obj if additional_obj is not None else getattr(existing, "additional", None),
            fetched_at=_get("fetched_at"),
            risk_score=_get("risk_score"),
            risk_level=_get("risk_level"),
            confidence_score=_get("confidence_score"),
            confidence_level=_get("confidence_level"),
            social_reputation_score=_get("social_reputation_score"),
            social_reputation_label=_get("social_reputation_label"),
        )

        saved = await self.company_repo.update(ruc, entity)
        return self.company_mapper.entity_to_dto(saved)


__all__ = ["UpdateCompanyByRucUseCase"]
