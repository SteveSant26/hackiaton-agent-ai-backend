"""Repositorio de usuarios para Beanie ODM."""

from typing import List, Optional, Tuple

from beanie import PydanticObjectId, SortDirection
from beanie.exceptions import CollectionWasNotInitialized

import infrastructure.db.beanie_state as beanie_state
from application.common.base_filter import BaseFilterParams
from application.common.pagination import PaginationParams
from application.common.sort import SortParams
from application.mappers.persistence.user_persistence_mapper import (
    UserPersistenceMapper,
)
from application.mixins.logging_mixin import LoggingMixin
from domain.entities import UserEntity
from domain.exceptions import DomainException
from domain.repositories import IUserRepository
from infrastructure.db.beanie_models.user_document import UserDocument
import datetime

DB_NOT_INITIALIZED_MSG = "Database not initialized"


class BeanieUserRepository(IUserRepository, LoggingMixin):
    """Repositorio de usuarios sobre Beanie ODM."""

    def __init__(self):
        super().__init__()
        self.mapper = UserPersistenceMapper()

    async def get_paginated(
        self,
        pagination: PaginationParams,
        filters: Optional[BaseFilterParams] = None,
        sort_params: Optional[SortParams] = None,
    ) -> Tuple[List[UserEntity], int]:
        query = {}
        if filters and getattr(filters, "search", None):
            query = {"email": {"$regex": filters.search, "$options": "i"}}

        # If Beanie isn't initialized, return empty results gracefully
        if not beanie_state.beanie_initialized:
            raise DomainException(
                DB_NOT_INITIALIZED_MSG,
                503,
                "database_unavailable",
            )
        # total count
        try:
            total = await UserDocument.find(query).count()
        except CollectionWasNotInitialized:
            self.logger.warning(
                "Beanie collection not initialized; returning empty users list"
            )
            return [], 0

        # sorting
        cursor = UserDocument.find(query)
        if sort_params and sort_params.sort_by:
            direction = (
                SortDirection.ASCENDING
                if (str(sort_params.sort_order).lower() != "desc")
                else SortDirection.DESCENDING
            )
            cursor = cursor.sort((sort_params.sort_by, direction))

        # pagination
        skip = (pagination.page - 1) * pagination.limit
        try:
            docs = await cursor.skip(skip).limit(pagination.limit).to_list()
        except CollectionWasNotInitialized:
            self.logger.warning(
                "Beanie collection not initialized during fetch; returning empty"
            )
            return [], 0
        return [self.mapper.to_entity(d) for d in docs], total

    async def get_by_id(self, entity_id: str) -> Optional[UserEntity]:
        if not beanie_state.beanie_initialized:
            raise DomainException(
                DB_NOT_INITIALIZED_MSG,
                503,
                "database_unavailable",
            )
        try:
            doc = await UserDocument.get(PydanticObjectId(entity_id))
        except CollectionWasNotInitialized:
            return None
        return self.mapper.to_entity(doc) if doc else None

    async def get_by_email(self, email: str) -> Optional[UserEntity]:
        if not beanie_state.beanie_initialized:
            raise DomainException(
                DB_NOT_INITIALIZED_MSG,
                503,
                "database_unavailable",
            )
        normalized = email.lower()
        try:
            doc = await UserDocument.find_one(UserDocument.email == normalized)
        except CollectionWasNotInitialized:
            return None
        return self.mapper.to_entity(doc) if doc else None

    async def count_all(self) -> int:  # type: ignore[override]
        if not beanie_state.beanie_initialized:
            raise DomainException(DB_NOT_INITIALIZED_MSG, 503, "database_unavailable")
        try:
            return int(await UserDocument.find({}).count())
        except CollectionWasNotInitialized:
            return 0

    async def list_created_since(self, since: datetime.datetime):  # type: ignore[override]
        if not beanie_state.beanie_initialized:
            raise DomainException(DB_NOT_INITIALIZED_MSG, 503, "database_unavailable")
        try:
            docs = await UserDocument.find({"created_at": {"$gte": since}}).to_list()
        except CollectionWasNotInitialized:
            return []
        return [self.mapper.to_entity(d) for d in docs]

    async def save(self, entity: UserEntity) -> UserEntity:
        if not beanie_state.beanie_initialized:
            raise DomainException(
                DB_NOT_INITIALIZED_MSG,
                503,
                "database_unavailable",
            )
        if entity.user_id:
            try:
                doc = await UserDocument.get(PydanticObjectId(entity.user_id))
            except CollectionWasNotInitialized:
                return entity
            if doc:
                doc.email = entity.email
                doc.username = entity.username
                doc.hashed_password = entity.hashed_password
                doc.role = entity.role
                doc.created_at = entity.created_at
                await doc.save()
                return self.mapper.to_entity(doc)
        # create new (usar mapper para respetar lógica de created_at)
        entity.email = entity.email.lower()
        doc = self.mapper.to_document(entity)
        try:
            # Asegurar created_at no sea None (fallback si default_factory no se aplicó todavía)
            if getattr(doc, "created_at", None) is None:
                import datetime

                doc.created_at = datetime.datetime.now(datetime.timezone.utc)
            await doc.insert()
        except CollectionWasNotInitialized:
            return entity
        self.logger.debug(
            f"Inserted user document id={doc.id} created_at={doc.created_at!r}"
        )
        # Fallback: si por alguna razón created_at sigue siendo None, establecerlo y persistir
        if getattr(doc, "created_at", None) is None:
            import datetime

            doc.created_at = datetime.datetime.now(datetime.timezone.utc)
            try:
                await doc.save()
                self.logger.debug(
                    f"Applied created_at fallback for user id={doc.id} value={doc.created_at!r}"
                )
            except Exception as e:  # pragma: no cover
                self.logger.warning(
                    f"Failed to persist created_at fallback for user id={doc.id}: {e}"
                )
        return self.mapper.to_entity(doc)

    async def delete(self, entity_id: str) -> None:
        if not beanie_state.beanie_initialized:
            raise DomainException(
                DB_NOT_INITIALIZED_MSG,
                503,
                "database_unavailable",
            )
        try:
            doc = await UserDocument.get(PydanticObjectId(entity_id))
        except CollectionWasNotInitialized:
            return None
        if doc:
            await doc.delete()

    async def update(self, entity_id: str, entity: UserEntity) -> UserEntity:
        if not beanie_state.beanie_initialized:
            raise DomainException(
                "Database not initialized",
                503,
                "database_unavailable",
            )
        try:
            doc = await UserDocument.get(PydanticObjectId(entity_id))
        except CollectionWasNotInitialized:
            return entity
        if not doc:
            return entity
        if getattr(entity, "email", None):
            doc.email = entity.email
        if getattr(entity, "username", None):
            doc.username = entity.username
        if getattr(entity, "role", None):
            doc.role = entity.role
        # update password only if provided (already hashed upstream)
        if getattr(entity, "hashed_password", None):
            doc.hashed_password = entity.hashed_password
        await doc.save()
        return self.mapper.to_entity(doc)
