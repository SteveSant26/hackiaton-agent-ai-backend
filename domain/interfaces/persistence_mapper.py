from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Generic, TypeVar

EntityType = TypeVar("EntityType")
DocumentType = TypeVar("DocumentType")


class IPersistenceMapper(ABC, Generic[EntityType, DocumentType]):
    """Abstracción para mappers de persistencia (Documento <-> Entidad)."""

    @abstractmethod
    def to_entity(self, doc: DocumentType) -> EntityType:
        """Convierte un documento de persistencia (p.ej., Mongo) a una entidad de dominio."""
        raise NotImplementedError

    def to_entities(self, docs: list[DocumentType]) -> list[EntityType]:
        """Convierte una lista de documentos de persistencia a entidades de dominio."""
        return [self.to_entity(doc) for doc in docs]

    @abstractmethod
    def to_document(self, entity: EntityType) -> DocumentType:
        """Convierte una entidad de dominio a un documento de persistencia."""
        raise NotImplementedError

    def to_documents(self, entities: list[EntityType]) -> list[DocumentType]:
        """Convierte una lista de entidades de dominio a documentos de persistencia."""
        return [self.to_document(entity) for entity in entities]
