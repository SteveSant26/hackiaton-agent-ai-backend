from typing import Optional, List, Tuple

from beanie import SortDirection, PydanticObjectId

from application.common.pagination import PaginationParams
from application.common.sort import SortParams
from application.common.base_filter import BaseFilterParams
from application.mappers.persistence.company_persistence_mapper import (
    CompanyPersistenceMapper,
)
from domain.entities import CompanyEntity
from domain.repositories.company_repository import ICompanyRepository
from infrastructure.db.beanie_models.company_document import CompanyDocument


class BeanieCompanyRepository(ICompanyRepository):
    """Repositorio de empresas sobre Beanie ODM."""

    def __init__(self):
        self.mapper = CompanyPersistenceMapper()

    async def get_paginated(
        self,
        pagination: PaginationParams,
        filters: Optional[BaseFilterParams] = None,
        sort_params: Optional[SortParams] = None,
    ) -> Tuple[List[CompanyEntity], int]:
        query = {}
        if filters and getattr(filters, "search", None):
            # Buscar por RUC o razón social
            query = {
                "$or": [
                    {"tax_id": {"$regex": filters.search, "$options": "i"}},
                    {"business_name": {"$regex": filters.search, "$options": "i"}},
                ]
            }

        total = await CompanyDocument.find(query).count()

        cursor = CompanyDocument.find(query)
        if sort_params and sort_params.sort_by:
            direction = (
                SortDirection.ASCENDING
                if (str(sort_params.sort_order or "asc").lower() != "desc")
                else SortDirection.DESCENDING
            )
            cursor = cursor.sort((sort_params.sort_by, direction))

        skip = (pagination.page - 1) * pagination.limit
        docs = await cursor.skip(skip).limit(pagination.limit).to_list()
        return [self.mapper.to_entity(d) for d in docs], total

    async def get_by_id(self, entity_id: str) -> Optional[CompanyEntity]:
        doc = await CompanyDocument.get(PydanticObjectId(entity_id))
        return self.mapper.to_entity(doc) if doc else None

    async def save(self, entity: CompanyEntity) -> CompanyEntity:
        # Upsert por tax_id
        existing = await CompanyDocument.find_one(
            CompanyDocument.tax_id == entity.tax_id
        )
        if existing:
            existing.business_name = entity.business_name
            existing.legal_status = entity.legal_status
            existing.ciiu = entity.ciiu
            existing.company_type = entity.company_type
            existing.incorporation_date = entity.incorporation_date
            existing.address = entity.address
            existing.representatives = entity.representatives or []
            existing.representative = entity.representative
            existing.source_url = entity.source_url
            existing.additional = (
                entity.additional.model_dump(exclude_none=True)
                if entity.additional
                else None
            )
            existing.fetched_at = entity.fetched_at
            await existing.save()
            return self.mapper.to_entity(existing)

        doc = self.mapper.to_document(entity)
        await doc.insert()
        return self.mapper.to_entity(doc)

    async def delete(self, entity_id: str) -> None:
        doc = await CompanyDocument.get(PydanticObjectId(entity_id))
        if doc:
            await doc.delete()

    async def update(self, entity_id: str, entity: CompanyEntity) -> CompanyEntity:
        doc = await CompanyDocument.get(PydanticObjectId(entity_id))
        if not doc:
            # si no existe, creamos basado en tax_id
            return await self.save(entity)
        doc.tax_id = entity.tax_id
        doc.business_name = entity.business_name
        doc.legal_status = entity.legal_status
        doc.ciiu = entity.ciiu
        doc.company_type = entity.company_type
        doc.incorporation_date = entity.incorporation_date
        doc.address = entity.address
        doc.representatives = entity.representatives or []
        doc.representative = entity.representative
        doc.source_url = entity.source_url
        doc.additional = (
            entity.additional.model_dump(exclude_none=True)
            if entity.additional
            else None
        )
        doc.fetched_at = entity.fetched_at
        await doc.save()
        return self.mapper.to_entity(doc)

    async def get_company_info(self) -> Optional[CompanyEntity]:
        # Devuelve el registro más reciente según created_at
        doc = (
            await CompanyDocument.find({})
            .sort(("created_at", SortDirection.DESCENDING))
            .first_or_none()
        )
        return self.mapper.to_entity(doc) if doc else None
