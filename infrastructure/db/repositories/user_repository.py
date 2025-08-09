"""Repositorio de usuarios para Beanie ODM."""

from typing import Optional, List, Tuple

from application.mappers.persistence.user_persistence_mapper import (
    UserPersistenceMapper,
)
from domain.entities import UserEntity
from domain.repositories import IUserRepository
from beanie import PydanticObjectId, SortDirection
from beanie.exceptions import CollectionWasNotInitialized
from infrastructure.db.beanie_models.user_document import UserDocument
from application.common.pagination import PaginationParams
from application.common.sort import SortParams
from application.common.base_filter import BaseFilterParams  # type: ignore[import-not-found]
from infrastructure.db.beanie_state import beanie_initialized


class BeanieUserRepository(IUserRepository):
    """Repositorio de usuarios sobre Beanie ODM."""

    def __init__(self):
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
        if not beanie_initialized:
            self.logger.warning("Beanie not initialized; returning empty users list")
            return [], 0
        # total count
        try:
            total = await UserDocument.find(query).count()
        except CollectionWasNotInitialized:
            self.logger.warning("Beanie collection not initialized; returning empty users list")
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
            self.logger.warning("Beanie collection not initialized during fetch; returning empty")
            return [], 0
        return [self.mapper.to_entity(d) for d in docs], total

    async def get_by_id(self, entity_id: str) -> Optional[UserEntity]:
        if not beanie_initialized:
            return None
        try:
            doc = await UserDocument.get(PydanticObjectId(entity_id))
        except CollectionWasNotInitialized:
            return None
        return self.mapper.to_entity(doc) if doc else None

    async def get_by_email(self, email: str) -> Optional[UserEntity]:
        if not beanie_initialized:
            return None
        try:
            doc = await UserDocument.find_one(UserDocument.email == email)
        except CollectionWasNotInitialized:
            return None
        return self.mapper.to_entity(doc) if doc else None

    async def save(self, entity: UserEntity) -> UserEntity:
        if not beanie_initialized:
            return entity
        if entity.user_id:
            try:
                doc = await UserDocument.get(PydanticObjectId(entity.user_id))
            except CollectionWasNotInitialized:
                return entity
            if doc:
                doc.email = entity.email
                doc.hashed_password = entity.hashed_password
                doc.created_at = entity.created_at
                await doc.save()
                return self.mapper.to_entity(doc)
        # create new
        doc = UserDocument(
            email=entity.email,
            hashed_password=entity.hashed_password,
            created_at=entity.created_at,
        )
        try:
            await doc.insert()
        except CollectionWasNotInitialized:
            return entity
        return self.mapper.to_entity(doc)

    async def delete(self, entity_id: str) -> None:
        if not beanie_initialized:
            return None
        try:
            doc = await UserDocument.get(PydanticObjectId(entity_id))
        except CollectionWasNotInitialized:
            return None
        if doc:
            await doc.delete()

    async def update(self, entity_id: str, entity: UserEntity) -> UserEntity:
        if not beanie_initialized:
            return entity
        try:
            doc = await UserDocument.get(PydanticObjectId(entity_id))
        except CollectionWasNotInitialized:
            return entity
        if not doc:
            return entity
        doc.email = entity.email
        doc.hashed_password = entity.hashed_password
        await doc.save()
        return self.mapper.to_entity(doc)
