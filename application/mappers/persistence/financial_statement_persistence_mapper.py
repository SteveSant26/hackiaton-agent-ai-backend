from __future__ import annotations
from domain.entities.financial_statement import FinancialStatementEntity
from infrastructure.db.beanie_models.financial_statement_document import FinancialStatementDocument

class FinancialStatementPersistenceMapper:
    @staticmethod
    def to_entity(doc: FinancialStatementDocument) -> FinancialStatementEntity:
        return FinancialStatementEntity(
            id=str(doc.id),
            tax_id=doc.tax_id,
            period=doc.period,
            sales=doc.sales,
            cash_flow=doc.cash_flow,
            assets=doc.assets,
            liabilities=doc.liabilities,
            equity=doc.equity,
            op_margin=doc.op_margin,
            liquidity_ratio=doc.liquidity_ratio,
            debt_ratio=doc.debt_ratio,
            income_volatility=doc.income_volatility,
            source_file_id=doc.source_file_id,
        )

    @staticmethod
    def to_document(entity: FinancialStatementEntity) -> FinancialStatementDocument:
        return FinancialStatementDocument(
            tax_id=entity.tax_id,
            period=entity.period,
            sales=entity.sales,
            cash_flow=entity.cash_flow,
            assets=entity.assets,
            liabilities=entity.liabilities,
            equity=entity.equity,
            op_margin=entity.op_margin,
            liquidity_ratio=entity.liquidity_ratio,
            debt_ratio=entity.debt_ratio,
            income_volatility=entity.income_volatility,
            source_file_id=entity.source_file_id,
        )

__all__ = ["FinancialStatementPersistenceMapper"]
