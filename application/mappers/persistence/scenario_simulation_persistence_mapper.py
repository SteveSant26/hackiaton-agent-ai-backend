from __future__ import annotations
from domain.entities.scenario_simulation import ScenarioSimulationEntity
from domain.interfaces.persistence_mapper import IPersistenceMapper
from infrastructure.db.beanie_models.scenario_simulation_document import ScenarioSimulationDocument

class ScenarioSimulationPersistenceMapper(IPersistenceMapper[ScenarioSimulationEntity, ScenarioSimulationDocument]):
    def to_entity(self, doc: ScenarioSimulationDocument) -> ScenarioSimulationEntity:
        return ScenarioSimulationEntity(
            id=str(doc.id),
            tax_id=doc.tax_id,
            application_id=doc.application_id,
            name=doc.name,
            deltas=doc.deltas,
            new_score=doc.new_score,
            new_risk_class=doc.new_risk_class,
            score_delta=doc.score_delta,
            recommended_credit_limit=doc.recommended_credit_limit,
        )

    def to_document(self, entity: ScenarioSimulationEntity) -> ScenarioSimulationDocument:
        return ScenarioSimulationDocument(
            tax_id=entity.tax_id,
            application_id=entity.application_id,
            name=entity.name,
            deltas=entity.deltas,
            new_score=entity.new_score,
            new_risk_class=entity.new_risk_class,
            score_delta=entity.score_delta,
            recommended_credit_limit=entity.recommended_credit_limit,
        )

__all__ = ["ScenarioSimulationPersistenceMapper"]
