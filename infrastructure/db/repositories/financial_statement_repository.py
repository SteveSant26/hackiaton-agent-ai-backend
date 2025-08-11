from __future__ import annotations
from typing import Optional
from beanie import SortDirection
from domain.entities.financial_statement import FinancialStatementEntity
from domain.repositories.financial_statement_repository import (
    IFinancialStatementRepository,
)
from infrastructure.db.beanie_models.financial_statement_document import (
    FinancialStatementDocument,
)
from application.mappers.persistence import FinancialStatementPersistenceMapper


class BeanieFinancialStatementRepository(IFinancialStatementRepository):
    def __init__(self, mapper: FinancialStatementPersistenceMapper | None = None):
        self._mapper = mapper or FinancialStatementPersistenceMapper()

    async def get_paginated(self, pagination, filters=None, sort_params=None):
        cursor = FinancialStatementDocument.find({}).sort(
            ("period", SortDirection.DESCENDING)
        )
        total = await cursor.count()
        skip = (pagination.page - 1) * pagination.limit
        docs = await cursor.skip(skip).limit(pagination.limit).to_list()
        return [self._mapper.to_entity(d) for d in docs], total

    async def get_by_id(self, entity_id: str) -> Optional[FinancialStatementEntity]:
        doc = await FinancialStatementDocument.get(entity_id)
        return self._mapper.to_entity(doc) if doc else None

    async def save(self, entity: FinancialStatementEntity) -> FinancialStatementEntity:
        doc = self._mapper.to_document(entity)
        await doc.insert()
        return self._mapper.to_entity(doc)

    async def delete(self, entity_id: str) -> None:
        doc = await FinancialStatementDocument.get(entity_id)
        if doc:
            await doc.delete()

    async def update(
        self, entity_id: str, entity: FinancialStatementEntity
    ) -> FinancialStatementEntity:
        doc = await FinancialStatementDocument.get(entity_id)
        if not doc:
            # Upsert semantics: create new if missing
            return await self.save(entity)
        for field in [
            "tax_id",
            "period",
            "sales",
            "cash_flow",
            "assets",
            "liabilities",
            "equity",
            "op_margin",
            "liquidity_ratio",
            "debt_ratio",
            "income_volatility",
            "source_file_id",
        ]:
            setattr(doc, field, getattr(entity, field))
        await doc.save()
        return self._mapper.to_entity(doc)

    async def get_latest(
        self, tax_id: str, limit: int = 3
    ) -> list[FinancialStatementEntity]:
        docs = (
            await FinancialStatementDocument.find({"tax_id": tax_id})
            .sort(("period", SortDirection.DESCENDING))
            .limit(limit)
            .to_list()
        )
        return [self._mapper.to_entity(d) for d in docs]
