from application.mixins.logging_mixin import LoggingMixin
from domain.entities.company import CompanyAdditionalInfo, CompanyEntity
from domain.interfaces.persistence_mapper import IPersistenceMapper
from infrastructure.db.beanie_models.company_document import CompanyDocument


class CompanyPersistenceMapper(
    LoggingMixin, IPersistenceMapper[CompanyEntity, CompanyDocument]
):
    """Mapper de persistencia: documento Mongo <-> CompanyEntity."""

    def to_entity(self, doc: CompanyDocument) -> CompanyEntity:
        additional = self._parse_additional(getattr(doc, "additional", None))

        entity_kwargs = {
            "tax_id": doc.tax_id,
            "business_name": doc.business_name,
            "legal_status": doc.legal_status,
            "ciiu": doc.ciiu,
            "company_type": doc.company_type,
            "incorporation_date": doc.incorporation_date,
            "address": doc.address,
            "representatives": doc.representatives or [],
            "representative": getattr(doc, "representative", None),
            "source_url": doc.source_url,
            "additional": additional,
            "fetched_at": getattr(doc, "fetched_at", None),
            "risk_score": getattr(doc, "risk_score", None),
            "risk_level": getattr(doc, "risk_level", None),
            "confidence_score": getattr(doc, "confidence_score", None),
            "confidence_level": getattr(doc, "confidence_level", None),
            "social_reputation_score": getattr(doc, "social_reputation_score", None),
            "social_reputation_label": getattr(doc, "social_reputation_label", None),
        }

        if isinstance(additional, dict):
            return CompanyEntity.model_construct(**entity_kwargs)

        return CompanyEntity(**entity_kwargs)

    def _parse_additional(self, doc_additional):
        """Return either a typed CompanyAdditionalInfo or the raw dict.

        Preserves known raw blocks (e.g., 'supercias_data_raw', 'sri_data') and
        falls back to raw dict on parse failures.
        """
        if not doc_additional:
            return None

        # If it's already a model-like object, attempt coercion.
        if not isinstance(doc_additional, dict):
            try:
                return CompanyAdditionalInfo(**doc_additional)  # type: ignore[arg-type]
            except Exception:
                return doc_additional

        raw_keys = set(doc_additional.keys())
        model_keys = set(CompanyAdditionalInfo.model_fields.keys())
        known_raw_keys = {"supercias_data_raw", "sri_data"}

        if raw_keys & known_raw_keys:
            return doc_additional

        if not raw_keys.issubset(model_keys):
            return doc_additional

        try:
            return CompanyAdditionalInfo(**doc_additional)  # type: ignore[arg-type]
        except Exception:
            return doc_additional

    def to_document(self, entity: CompanyEntity) -> CompanyDocument:
        # Allow storing either a CompanyAdditionalInfo model or a raw dict produced
        # by scrapers. This preserves raw 'additional' blocks when they don't
        # fully match the CompanyAdditionalInfo schema.
        if isinstance(entity.additional, dict):
            additional_dict = entity.additional
        else:
            additional_dict = (
                entity.additional.model_dump(exclude_none=True)
                if entity.additional
                else None
            )
        doc_kwargs = {
            "tax_id": entity.tax_id,
            "business_name": entity.business_name,
            "legal_status": entity.legal_status,
            "ciiu": entity.ciiu,
            "company_type": entity.company_type,
            "incorporation_date": entity.incorporation_date,
            "address": entity.address,
            "representatives": entity.representatives or [],
            "representative": entity.representative,
            "source_url": entity.source_url,
            "additional": additional_dict,
            "fetched_at": entity.fetched_at,
            "risk_score": entity.risk_score,
            "risk_level": entity.risk_level,
            "confidence_score": entity.confidence_score,
            "confidence_level": entity.confidence_level,
            "social_reputation_score": entity.social_reputation_score,
            "social_reputation_label": entity.social_reputation_label,
        }

        # Use model_construct to avoid Beanie collection initialization side-effects
        # during unit tests or in environments where the ODM is not configured.
        return CompanyDocument.model_construct(**doc_kwargs)
