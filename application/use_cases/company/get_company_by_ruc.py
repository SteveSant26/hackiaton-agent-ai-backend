from typing import Dict, Any, Optional
from datetime import datetime, timezone, timedelta

from application.mixins.dto_mapper_mixin import EntityToDTOMapper
from application.use_cases.base_use_case import BaseUseCase
from domain.entities.company import CompanyAdditionalInfo, CompanyEntity
from domain.interfaces.company_scrapper import ICompanyDataSource
from domain.repositories.company_repository import ICompanyRepository
from domain.interfaces.risk_scoring_service import IRiskScoringService
from dtos.response.company.company_response_dto import CompanyResponseDTO


class GetCompanyByRucUseCase(BaseUseCase[str, CompanyResponseDTO]):
    """Obtiene info de empresa por RUC usando el scraper y la persiste (upsert)."""

    def __init__(
        self,
        company_repo: ICompanyRepository,
        data_source: ICompanyDataSource,
        risk_scoring: IRiskScoringService | None,
        company_mapper: EntityToDTOMapper,
    ):
        super().__init__()
        self.company_repo = company_repo
        self.data_source = data_source
        self.company_mapper = company_mapper
        self.risk_scoring = risk_scoring

    # --- helpers ---------------------------------------------------------
    @staticmethod
    def _parse_additional(additional_raw: Any) -> Optional[CompanyAdditionalInfo]:
        # Prefer typed CompanyAdditionalInfo, but if parsing fails return the
        # raw dict so we don't lose scraped details.
        if isinstance(additional_raw, dict):
            try:
                return CompanyAdditionalInfo(**additional_raw)
            except Exception:
                return additional_raw  # preserve raw for traceability
        return None

    @staticmethod
    def _get_allowed_fields() -> set[str]:
        try:
            return set(CompanyEntity.model_fields.keys())  # pydantic v2
        except AttributeError:  # pragma: no cover - compat v1
            return set(getattr(CompanyEntity, "__fields__", {}).keys())

    def _build_entity_payload(
        self,
        raw: Dict[str, Any],
        *,
        fetched_at: Any,
        additional_obj: Optional[CompanyAdditionalInfo],
    ) -> Dict[str, Any]:
        allowed = self._get_allowed_fields()
        entity_payload = {
            k: v
            for k, v in raw.items()
            if k in allowed and k not in ("additional", "fetched_at")
        }
        # defaults for optional domain fields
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

        # required business_name fallback
        entity_payload["business_name"] = entity_payload.get("business_name") or ""
        if fetched_at:
            entity_payload["fetched_at"] = fetched_at
        if additional_obj is not None:
            entity_payload["additional"] = additional_obj
        return entity_payload

    def _merge_with_existing(
        self, payload: Dict[str, Any], existing: Optional[CompanyEntity]
    ) -> Dict[str, Any]:
        if not existing:
            return payload

        def choose(new_val: Any, old_val: Any) -> Any:
            if new_val is None:
                return old_val
            if isinstance(new_val, str) and new_val.strip() == "":
                return old_val
            if isinstance(new_val, list) and len(new_val) == 0:
                return old_val
            return new_val

        merged = dict(payload)
        # Iterate through known entity fields only
        for k in self._get_allowed_fields():
            if k in ("tax_id",):
                continue
            new_v = merged.get(k, None)
            old_v = getattr(existing, k, None)
            merged[k] = choose(new_v, old_v)

        # If 'additional' was not provided this run, keep the existing one
        if (
            "additional" not in merged
            and getattr(existing, "additional", None) is not None
        ):
            merged["additional"] = existing.additional

        return merged

    def _apply_scoring(self, entity: CompanyEntity, ruc: str) -> None:
        if self.risk_scoring is None:
            return
        try:
            scoring = self.risk_scoring.compute({"company": {"tax_id": ruc}})
            risk_score = float(scoring.get("final_score") or 0.0)
            risk_level = scoring.get("risk_level") or None
            # heuristic: confidence mirrors risk score for now
            confidence_score = risk_score
            if confidence_score >= 0.80:
                confidence_level = "Alta"
            elif confidence_score >= 0.60:
                confidence_level = "Moderada"
            else:
                confidence_level = "Baja"
            entity.risk_score = risk_score
            entity.risk_level = risk_level
            entity.confidence_score = confidence_score
            entity.confidence_level = confidence_level
        except Exception:
            # Non-blocking if scoring fails
            pass

    async def execute(
        self, ruc: str, force_refresh: bool = False
    ) -> CompanyResponseDTO:
        # Fetch existing to avoid overwriting user-provided fields with empty values
        existing = await self.company_repo.get_by_id(ruc)

        # Short-circuit if data is fresh and no explicit refresh requested
        if existing is not None and not force_refresh:
            ts = getattr(existing, "fetched_at", None)
            fetched_ts: Optional[datetime] = None
            if isinstance(ts, str) and ts:
                try:
                    fetched_ts = datetime.fromisoformat(ts.replace("Z", "+00:00"))
                except Exception:
                    fetched_ts = None
            if fetched_ts is not None:
                if datetime.now(timezone.utc) - fetched_ts < timedelta(hours=24):
                    return self.company_mapper.entity_to_dto(existing)
        raw: Dict[str, Any] = await self.data_source.get_company_info_by_ruc(ruc)
        fetched_at = raw.pop("_fetched_at", None) or raw.get("fetched_at")
        additional_obj = self._parse_additional(raw.pop("additional", None))

        entity_payload = self._build_entity_payload(
            raw, fetched_at=fetched_at, additional_obj=additional_obj
        )
        entity_payload = self._merge_with_existing(entity_payload, existing)

        # If scraping reported an error, return a DTO without persisting
        entity = CompanyEntity(**entity_payload)
        scraping_error = raw.get("error")
        if scraping_error:
            dto = self.company_mapper.entity_to_dto(entity)
            try:
                dto.error = scraping_error  # type: ignore[attr-defined]
            except Exception:
                pass
            return dto

        # Apply scoring if available
        self._apply_scoring(entity, ruc)

        saved = await self.company_repo.save(entity)
        return self.company_mapper.entity_to_dto(saved)
