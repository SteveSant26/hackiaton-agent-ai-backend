from __future__ import annotations
from domain.entities.credit_application import CreditApplicationEntity
from domain.interfaces.persistence_mapper import IPersistenceMapper
from infrastructure.db.beanie_models.credit_application_document import (
    CreditApplicationDocument,
)
from domain.enums import CreditApplicationStatus


class CreditApplicationPersistenceMapper(
    IPersistenceMapper[CreditApplicationEntity, CreditApplicationDocument]
):
    def to_entity(self, doc: CreditApplicationDocument) -> CreditApplicationEntity:
        return CreditApplicationEntity(
            id=str(doc.id),
            tax_id=doc.tax_id,
            status=doc.status,
            submitted_files_ids=doc.submitted_files_ids,
            social_handle=doc.social_handle,
            references_raw=doc.references_raw,
            notes=doc.notes,
        )

    def to_document(self, entity: CreditApplicationEntity) -> CreditApplicationDocument:
        status = (
            entity.status
            if isinstance(entity.status, CreditApplicationStatus)
            else CreditApplicationStatus(entity.status)
        )
        return CreditApplicationDocument(
            tax_id=entity.tax_id,
            status=status,
            submitted_files_ids=entity.submitted_files_ids,
            social_handle=entity.social_handle,
            references_raw=entity.references_raw,
            notes=entity.notes,
        )


__all__ = ["CreditApplicationPersistenceMapper"]
