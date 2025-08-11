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


class BeanieFinancialStatementRepository(IFinancialStatementRepository):
    async def get_paginated(self, pagination, filters=None, sort_params=None):
        cursor = FinancialStatementDocument.find({}).sort(
            ("period", SortDirection.DESCENDING)
        )
        total = await cursor.count()
        skip = (pagination.page - 1) * pagination.limit
        docs = await cursor.skip(skip).limit(pagination.limit).to_list()
        return [self._to_entity(d) for d in docs], total

    async def get_by_id(self, entity_id: str) -> Optional[FinancialStatementEntity]:
        doc = await FinancialStatementDocument.get(entity_id)
        return self._to_entity(doc) if doc else None

    async def save(self, entity: FinancialStatementEntity) -> FinancialStatementEntity:
        doc = self._to_doc(entity)
        await doc.insert()
        return self._to_entity(doc)

    async def delete(self, entity_id: str) -> None:
        doc = await FinancialStatementDocument.get(entity_id)
        if doc:
            await doc.delete()

    async def update(
        self, entity_id: str, entity: FinancialStatementEntity
    ) -> FinancialStatementEntity:
        doc = await FinancialStatementDocument.get(entity_id)
        if not doc:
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
        return self._to_entity(doc)

    async def get_latest(
        self, tax_id: str, limit: int = 3
    ) -> list[FinancialStatementEntity]:
        docs = (
            await FinancialStatementDocument.find({"tax_id": tax_id})
            .sort(("period", SortDirection.DESCENDING))
            .limit(limit)
            .to_list()
        )
        return [self._to_entity(d) for d in docs]

    def _to_entity(self, d: FinancialStatementDocument) -> FinancialStatementEntity:
        return FinancialStatementEntity(
            id=str(d.id),
            tax_id=d.tax_id,
            period=d.period,
            sales=d.sales,
            cash_flow=d.cash_flow,
            assets=d.assets,
            liabilities=d.liabilities,
            equity=d.equity,
            op_margin=d.op_margin,
            liquidity_ratio=d.liquidity_ratio,
            debt_ratio=d.debt_ratio,
            income_volatility=d.income_volatility,
            source_file_id=d.source_file_id,
        )

    def _to_doc(self, e: FinancialStatementEntity) -> FinancialStatementDocument:
        return FinancialStatementDocument(
            id=e.id,
            tax_id=e.tax_id,
            period=e.period,
            sales=e.sales,
            cash_flow=e.cash_flow,
            assets=e.assets,
            liabilities=e.liabilities,
            equity=e.equity,
            op_margin=e.op_margin,
            liquidity_ratio=e.liquidity_ratio,
            debt_ratio=e.debt_ratio,
            income_volatility=e.income_volatility,
            source_file_id=e.source_file_id,
        )
