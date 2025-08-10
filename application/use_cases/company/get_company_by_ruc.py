from typing import Dict

from application.mixins.dto_mapper_mixin import EntityToDTOMapper
from application.use_cases.base_use_case import BaseUseCase
from domain.entities.company import CompanyAdditionalInfo, CompanyEntity
from domain.interfaces.company_scrapper import ICompanyDataSource
from domain.repositories.company_repository import ICompanyRepository
from dtos.response.company.company_response_dto import CompanyResponseDTO


class GetCompanyByRucUseCase(BaseUseCase[str, CompanyResponseDTO]):
    """Obtiene info de empresa por RUC usando el scraper y la persiste (upsert)."""

    def __init__(
        self,
        company_repo: ICompanyRepository,
        data_source: ICompanyDataSource,
        company_mapper: EntityToDTOMapper,
    ):
        super().__init__()
        self.company_repo = company_repo
        self.data_source = data_source
        self.company_mapper = company_mapper

    async def execute(self, ruc: str) -> CompanyResponseDTO:
        raw: Dict = await self.data_source.get_company_info_by_ruc(ruc)

        # 1. Normalizamos campos de timestamp (permitiendo origen '_fetched_at')
        fetched_at = raw.pop("_fetched_at", None) or raw.get("fetched_at")

        # 2. Parseamos bloque adicional si existe evitando colisión de kwargs
        additional_raw = raw.pop("additional", None)
        additional_obj = None
        if isinstance(additional_raw, dict):
            try:  # tolerante a cambios de esquema externos
                additional_obj = CompanyAdditionalInfo(**additional_raw)
            except Exception:
                additional_obj = None

        # 3. Filtramos únicamente los campos aceptados por la entidad para
        #    ignorar flags internos como _http_error, _cache_hit, error, etc.
        try:
            allowed_fields = set(CompanyEntity.model_fields.keys())  # pydantic v2
        except AttributeError:  # pragma: no cover - compat v1
            allowed_fields = set(getattr(CompanyEntity, "__fields__", {}).keys())

        entity_payload = {
            k: v
            for k, v in raw.items()
            if k in allowed_fields and k not in ("additional", "fetched_at")
        }

        # 3.1 Defaults para campos críticos cuando vienen ausentes (ej: error early en scraper)
        # Mantener None donde el modelo permite Optional y vacíos seguros para strings requeridas.
        defaults = {
            "legal_status": None,
            "ciiu": None,
            "company_type": None,
            "incorporation_date": None,
            "address": None,
            "source_url": None,
            "representatives": [],
        }
        for key, val in defaults.items():
            entity_payload.setdefault(key, val)

        # 4. business_name es requerido en el modelo; si scraper no lo obtuvo
        #    (e.g. fallback HTTP incompleto) usamos cadena vacía para evitar
        #    excepción y permitir re-intentos posteriores.
        entity_payload["business_name"] = entity_payload.get("business_name") or ""

        if fetched_at:
            entity_payload["fetched_at"] = fetched_at
        if additional_obj is not None:
            entity_payload["additional"] = additional_obj

        # Si hubo error de scraping, devolvemos DTO sin persistir (evitamos guardar entradas incompletas)
        scraping_error = raw.get("error")
        entity = CompanyEntity(**entity_payload)
        if scraping_error:
            # Marcamos en DTO agregando metadata mínima (no persistido)
            dto = self.company_mapper.entity_to_dto(entity)
            # type: ignore[attr-defined] si DTO permite atributos extra, de lo contrario se ignora
            try:
                dto.error = scraping_error  # type: ignore
            except Exception:
                pass
            return dto

        saved = await self.company_repo.save(entity)
        return self.company_mapper.entity_to_dto(saved)
