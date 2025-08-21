import pytest
from types import SimpleNamespace

from application.mappers.persistence.company_persistence_mapper import (
    CompanyPersistenceMapper,
)
from infrastructure.db.beanie_models.company_document import CompanyDocument


def test_persists_raw_additional_dict():
    mapper = CompanyPersistenceMapper()

    raw_additional = {
        "supercias_data_raw": {
            "unexpected_field": "valor crudo",
            "nested": {"a": 1, "b": [1, 2, 3]},
        },
        "sri_data": {"status": "activo"},
    }

    # Simulate a document read from the DB that contains a raw 'additional' dict.
    # Use a SimpleNamespace to avoid Beanie/Pydantic collection initialization.
    doc = SimpleNamespace(
        tax_id="1790012345001",
        business_name="Empresa Ejemplo S.A.",
        additional=raw_additional,
    legal_status=None,
    ciiu=None,
    company_type=None,
    incorporation_date=None,
    address=None,
    representatives=None,
        representative=None,
        source_url=None,
        fetched_at=None,
        risk_score=None,
        risk_level=None,
        confidence_score=None,
        confidence_level=None,
        social_reputation_score=None,
        social_reputation_label=None,
    )

    entity = mapper.to_entity(doc)

    # The mapper should return the raw dict for 'additional' when it cannot be parsed
    # into the typed CompanyAdditionalInfo model
    assert isinstance(entity.additional, dict)
    assert entity.additional == raw_additional

    # When converting back to a document, the raw dict must be preserved
    doc2 = mapper.to_document(entity)
    assert doc2.additional == raw_additional
