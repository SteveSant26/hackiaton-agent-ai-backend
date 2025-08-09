from application.mixins.logging_mixin import LoggingMixin
from domain.interfaces.persistence_mapper import IPersistenceMapper
from domain.entities.company import CompanyEntity
from infrastructure.db.beanie_models.company_document import CompanyDocument


class CompanyPersistenceMapper(
    LoggingMixin, IPersistenceMapper[CompanyEntity, CompanyDocument]
):
    """Mapper de persistencia: documento Mongo <-> CompanyEntity."""

    def to_entity(self, doc: CompanyDocument) -> CompanyEntity:
        return CompanyEntity(
            tax_id=doc.tax_id,
            business_name=doc.business_name,
            legal_status=doc.legal_status,
            ciiu=doc.ciiu,
            company_type=doc.company_type,
            incorporation_date=doc.incorporation_date,
            address=doc.address,
            representatives=doc.representatives or [],
            source_url=doc.source_url,
        )

    def to_document(self, entity: CompanyEntity) -> CompanyDocument:
        return CompanyDocument(
            tax_id=entity.tax_id,
            business_name=entity.business_name,
            legal_status=entity.legal_status,
            ciiu=entity.ciiu,
            company_type=entity.company_type,
            incorporation_date=entity.incorporation_date,
            address=entity.address,
            representatives=entity.representatives or [],
            source_url=entity.source_url,
        )
