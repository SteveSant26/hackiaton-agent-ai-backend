from __future__ import annotations

from abc import ABC
from typing import Any, Generic, TypeVar

from .base_mongo_read_repository import BaseReadOnlyMongoRepository
from .base_mongo_write_repository import BaseWriteOnlyMongoRepository
from domain.interfaces.persistence_mapper import IPersistenceMapper

EntityType = TypeVar("EntityType")
FilterType = TypeVar("FilterType")
DocumentType = TypeVar("DocumentType")


class BaseMongoRepository(
    BaseReadOnlyMongoRepository[EntityType, FilterType],
    BaseWriteOnlyMongoRepository[EntityType],
    Generic[EntityType, FilterType],
    ABC,
):
    """Repositorio base Mongo que combina lectura y escritura y usa un mapper externo."""

    def __init__(
        self, collection, mapper: IPersistenceMapper[EntityType, DocumentType]
    ):
        BaseReadOnlyMongoRepository.__init__(self, collection, mapper)
        BaseWriteOnlyMongoRepository.__init__(self, collection, mapper)
