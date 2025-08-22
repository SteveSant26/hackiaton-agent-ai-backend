from __future__ import annotations

from abc import ABC
from typing import Any, Generic, List, Optional, Tuple, TypeVar

from bson import ObjectId
from motor.motor_asyncio import AsyncIOMotorCollection

from application.common.pagination import PaginationParams
from application.mixins.logging_mixin import LoggingMixin
from domain.interfaces.persistence_mapper import IPersistenceMapper

EntityType = TypeVar("EntityType")
FilterType = TypeVar("FilterType")
DocumentType = TypeVar("DocumentType")


class BaseReadOnlyMongoRepository(Generic[EntityType, FilterType], LoggingMixin, ABC):
    """Base de solo lectura sobre MongoDB con paginación y ordenamiento opcional."""

    def __init__(
        self,
        collection: AsyncIOMotorCollection,
        mapper: IPersistenceMapper[EntityType, DocumentType],
    ):
        self.collection = collection
        self.mapper = mapper

    # --- Helpers ---
    def _build_query(self, _filters: Optional[FilterType]) -> dict:
        """Convierte filtros a un query de MongoDB. Overridable."""
        return {}

    def _to_object_id(self, value: str | ObjectId) -> ObjectId | str:
        try:
            return ObjectId(value) if isinstance(value, str) else value
        except Exception:
            return value  # keep as-is if not a valid ObjectId

    # --- IReadOnlyRepository impl ---
    async def get_paginated(
        self,
        pagination: PaginationParams,
        filters: Optional[FilterType] = None,
        sort_params: Optional[Any] = None,
    ) -> Tuple[List[EntityType], int]:
        query = self._build_query(filters)
        total = await self.collection.count_documents(query)

        cursor = self.collection.find(query)

        # Optional sorting using SortParams (sort_by, sort_order)
        sort_by = getattr(sort_params, "sort_by", None)
        sort_order = getattr(sort_params, "sort_order", "asc")
        if sort_by:
            direction = 1 if str(sort_order).lower() != "desc" else -1
            try:
                cursor = cursor.sort([(sort_by, direction)])
            except Exception:
                self.logger.debug(
                    "[repo] Sort inválido o falló en Mongo, se ignora",
                    extra={"sort_by": sort_by, "direction": direction},
                )

        skip = (pagination.page - 1) * pagination.limit
        cursor = cursor.skip(skip).limit(pagination.limit)
        docs = await cursor.to_list(length=pagination.limit)
        return [self.mapper.to_entity(d) for d in docs], total

    async def get_by_id(self, entity_id: str) -> Optional[EntityType]:
        _id = self._to_object_id(entity_id)
        doc = await self.collection.find_one({"_id": _id})
        return self.mapper.to_entity(doc) if doc else None
