from __future__ import annotations

from abc import ABC
from typing import Any, Generic, Optional, TypeVar, Dict, cast

from application.mixins.logging_mixin import LoggingMixin
from bson import ObjectId
from motor.motor_asyncio import AsyncIOMotorCollection
from domain.interfaces.persistence_mapper import IPersistenceMapper

EntityType = TypeVar("EntityType")
DocumentType = TypeVar("DocumentType")


class BaseWriteOnlyMongoRepository(Generic[EntityType], LoggingMixin, ABC):
    """Base de solo escritura sobre MongoDB (save, update, delete)."""

    def __init__(
        self,
        collection: AsyncIOMotorCollection,
        mapper: IPersistenceMapper[EntityType, DocumentType],
    ):
        self.collection = collection
        self.mapper = mapper

    def _to_object_id(self, value: str | ObjectId) -> ObjectId | str:
        try:
            return ObjectId(value) if isinstance(value, str) else value
        except Exception:
            return value

    async def save(self, entity: EntityType) -> EntityType:
        # Legacy Motor path expects a dict document
        raw = self.mapper.to_document(entity)
        doc: Dict[str, Any] = cast(Dict[str, Any], raw)
        if doc.get("_id"):
            await self.collection.update_one(
                {"_id": doc["_id"]}, {"$set": doc}, upsert=True
            )
            new_doc = await self.collection.find_one({"_id": doc["_id"]})
        else:
            res = await self.collection.insert_one(doc)
            new_doc = await self.collection.find_one({"_id": res.inserted_id})
        if not new_doc:
            raise RuntimeError("Failed to persist document")
        return self.mapper.to_entity(new_doc)

    async def update(self, entity_id: str, entity: EntityType) -> EntityType:
        raw = self.mapper.to_document(entity)
        doc: Dict[str, Any] = cast(Dict[str, Any], raw)

        # Do not attempt to update the immutable _id field
        if "_id" in doc:
            doc.pop("_id", None)

        _id = self._to_object_id(entity_id)
        await self.collection.update_one({"_id": _id}, {"$set": doc})
        new_doc = await self.collection.find_one({"_id": _id})
        if not new_doc:
            raise RuntimeError("Failed to update document")
        return self.mapper.to_entity(new_doc)

    async def delete(self, entity_id: str) -> None:
        _id = self._to_object_id(entity_id)
        await self.collection.delete_one({"_id": _id})
