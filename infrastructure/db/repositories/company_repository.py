from datetime import datetime, timezone
from typing import List, Optional, Tuple

from beanie import SortDirection

from application.common.base_filter import BaseFilterParams
from application.common.pagination import PaginationParams
from application.common.sort import SortParams
from application.mappers.persistence.company_persistence_mapper import (
    CompanyPersistenceMapper,
)
from domain.entities import CompanyEntity
from domain.repositories.company_repository import ICompanyRepository
from infrastructure.db.beanie_models.company_document import CompanyDocument

# Constantes para cláusulas regex
REGEX_KEY = "$regex"
OPTIONS_KEY = "$options"


def _regex_clause(field: str, value: str) -> dict:
    return {field: {REGEX_KEY: value, OPTIONS_KEY: "i"}}


def _parse_date(value):
    if isinstance(value, str):
        try:
            return datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            try:
                return datetime.strptime(value, "%Y-%m-%d").replace(tzinfo=timezone.utc)
            except ValueError:
                return None
    return value


def build_company_query(filters: Optional[BaseFilterParams]) -> dict:
    """Construye el diccionario de consulta Mongo para CompanyDocument."""
    if not filters:
        return {}

    and_clauses: list[dict] = []

    # Búsqueda global
    search_val = getattr(filters, "search", None)
    if isinstance(search_val, str) and search_val.strip():
        and_clauses.append(
            {
                "$or": [
                    _regex_clause("tax_id", search_val),
                    _regex_clause("business_name", search_val),
                ]
            }
        )

    # Filtros específicos
    for field in ("tax_id", "business_name", "legal_status", "ciiu", "company_type"):
        value = getattr(filters, field, None)
        if value:
            and_clauses.append(_regex_clause(field, value))

    # Rangos created_at
    created_after = _parse_date(getattr(filters, "created_after", None))
    if created_after:
        and_clauses.append({"created_at": {"$gte": created_after}})
    created_before = _parse_date(getattr(filters, "created_before", None))
    if created_before:
        and_clauses.append({"created_at": {"$lte": created_before}})

    return {"$and": and_clauses} if and_clauses else {}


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
        query = build_company_query(filters)

        total = await CompanyDocument.find(query).count()

        cursor = CompanyDocument.find(query)

        # Ordenamiento: por defecto updated_at/created_at desc si no se especifica
        if sort_params and sort_params.sort_by:
            direction = (
                SortDirection.ASCENDING
                if (str(sort_params.sort_order or "asc").lower() != "desc")
                else SortDirection.DESCENDING
            )
            cursor = cursor.sort((sort_params.sort_by, direction))
        else:
            # Fallback: created_at desc (si existe)
            cursor = cursor.sort(("created_at", SortDirection.DESCENDING))

        skip = (pagination.page - 1) * pagination.limit
        docs = await cursor.skip(skip).limit(pagination.limit).to_list()
        return [self.mapper.to_entity(d) for d in docs], total

    async def get_by_id(self, entity_id: str) -> Optional[CompanyEntity]:
        """Obtiene una empresa por su tax_id (RUC).

        Nota: En esta capa 'entity_id' es el RUC. No usamos ObjectId como identificador
        lógico de dominio para Company.
        """
        doc = await CompanyDocument.find_one({"tax_id": entity_id})
        return self.mapper.to_entity(doc) if doc else None

    async def save(self, entity: CompanyEntity) -> CompanyEntity:
        # Upsert por tax_id
        # Usamos dict query para evitar AttributeError en pydantic v2/Beanie
        existing = await CompanyDocument.find_one({"tax_id": entity.tax_id})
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
            if isinstance(entity.additional, dict):
                existing.additional = entity.additional
            elif entity.additional:
                existing.additional = entity.additional.model_dump(exclude_none=True)
            else:
                existing.additional = None
            existing.fetched_at = entity.fetched_at
            existing.risk_score = entity.risk_score
            existing.risk_level = entity.risk_level
            existing.confidence_score = entity.confidence_score
            existing.confidence_level = entity.confidence_level
            existing.social_reputation_score = entity.social_reputation_score
            existing.social_reputation_label = entity.social_reputation_label
            await existing.save()
            return self.mapper.to_entity(existing)

        doc = self.mapper.to_document(entity)
        await doc.insert()
        return self.mapper.to_entity(doc)

    async def delete(self, entity_id: str) -> None:
        doc = await CompanyDocument.find_one({"tax_id": entity_id})
        if doc:
            await doc.delete()

    async def update(self, entity_id: str, entity: CompanyEntity) -> CompanyEntity:
        doc = await CompanyDocument.find_one({"tax_id": entity_id})
        if not doc:
            # si no existe, creamos basado en tax_id
            return await self.save(entity)
        # Actualizamos campos (tax_id podría cambiar, pero normalmente se mantiene)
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
        if isinstance(entity.additional, dict):
            doc.additional = entity.additional
        elif entity.additional:
            doc.additional = entity.additional.model_dump(exclude_none=True)
        else:
            doc.additional = None
        doc.fetched_at = entity.fetched_at
        doc.risk_score = entity.risk_score
        doc.risk_level = entity.risk_level
        doc.confidence_score = entity.confidence_score
        doc.confidence_level = entity.confidence_level
        doc.social_reputation_score = entity.social_reputation_score
        doc.social_reputation_label = entity.social_reputation_label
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
