from application.mixins.logging_mixin import LoggingMixin
from domain.entities.company import CompanyAdditionalInfo, CompanyEntity
from domain.interfaces.persistence_mapper import IPersistenceMapper
from infrastructure.db.beanie_models.company_document import CompanyDocument


class CompanyPersistenceMapper(
    LoggingMixin, IPersistenceMapper[CompanyEntity, CompanyDocument]
):
    """Mapper de persistencia: documento Mongo <-> CompanyEntity."""

    def to_entity(self, doc: CompanyDocument) -> CompanyEntity:
        additional = None
        if getattr(doc, "additional", None):
            try:
                additional = CompanyAdditionalInfo(**doc.additional)  # type: ignore[arg-type]
            except Exception:
                # Si cambia el schema, ignoramos silenciosamente para no romper.
                additional = None
        return CompanyEntity(
            tax_id=doc.tax_id,
            business_name=doc.business_name,
            legal_status=doc.legal_status,
            ciiu=doc.ciiu,
            company_type=doc.company_type,
            incorporation_date=doc.incorporation_date,
            address=doc.address,
            representatives=doc.representatives or [],
            representative=getattr(doc, "representative", None),
            source_url=doc.source_url,
            additional=additional,
            fetched_at=getattr(doc, "fetched_at", None),
            risk_score=getattr(doc, "risk_score", None),
            risk_level=getattr(doc, "risk_level", None),
            confidence_score=getattr(doc, "confidence_score", None),
            confidence_level=getattr(doc, "confidence_level", None),
            social_reputation_score=getattr(doc, "social_reputation_score", None),
            social_reputation_label=getattr(doc, "social_reputation_label", None),
        )

    def to_document(self, entity: CompanyEntity) -> CompanyDocument:
        additional_dict = (
            entity.additional.model_dump(exclude_none=True)
            if entity.additional
            else None
        )
        return CompanyDocument(
            tax_id=entity.tax_id,
            business_name=entity.business_name,
            legal_status=entity.legal_status,
            ciiu=entity.ciiu,
            company_type=entity.company_type,
            incorporation_date=entity.incorporation_date,
            address=entity.address,
            representatives=entity.representatives or [],
            representative=entity.representative,
            source_url=entity.source_url,
            additional=additional_dict,
            fetched_at=entity.fetched_at,
            risk_score=entity.risk_score,
            risk_level=entity.risk_level,
            confidence_score=entity.confidence_score,
            confidence_level=entity.confidence_level,
            social_reputation_score=entity.social_reputation_score,
            social_reputation_label=entity.social_reputation_label,
        )
