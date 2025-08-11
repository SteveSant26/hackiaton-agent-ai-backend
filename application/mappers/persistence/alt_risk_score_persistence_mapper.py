from __future__ import annotations
from domain.entities.alt_risk_score import AltRiskScoreEntity, DriverContribution
from domain.interfaces.persistence_mapper import IPersistenceMapper
from infrastructure.db.beanie_models.alt_risk_score_document import AltRiskScoreDocument

class AltRiskScorePersistenceMapper(IPersistenceMapper[AltRiskScoreEntity, AltRiskScoreDocument]):
    def to_entity(self, doc: AltRiskScoreDocument) -> AltRiskScoreEntity:
        return AltRiskScoreEntity(
            id=str(doc.id),
            tax_id=doc.tax_id,
            application_id=doc.application_id,
            score=doc.score,
            risk_class=doc.risk_class,
            recommended_credit_limit=doc.recommended_credit_limit,
            dimension_breakdown=doc.dimension_breakdown,
            driver_contributions=[DriverContribution(**c) for c in doc.driver_contributions],
            missing_variables=doc.missing_variables,
        )

    def to_document(self, entity: AltRiskScoreEntity) -> AltRiskScoreDocument:
        return AltRiskScoreDocument(
            tax_id=entity.tax_id,
            application_id=entity.application_id,
            score=entity.score,
            risk_class=entity.risk_class,
            recommended_credit_limit=entity.recommended_credit_limit,
            dimension_breakdown=entity.dimension_breakdown,
            driver_contributions=[c.model_dump() for c in entity.driver_contributions],
            missing_variables=entity.missing_variables,
        )

__all__ = ["AltRiskScorePersistenceMapper"]
