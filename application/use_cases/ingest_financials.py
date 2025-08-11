from __future__ import annotations

"""IngestFinancialsUseCase

Normaliza y persiste estados financieros provenientes de archivos parseados (PDF/Excel).
Calcula métricas derivadas si faltan: op_margin, liquidity_ratio, debt_ratio, income_volatility.
Mantiene responsabilidades de parsing fuera (parsers en infraestructura) – aquí solo mapping lógico y repositorio.
"""

from typing import Iterable, List
import uuid

from application.use_cases.base_use_case import BaseUseCase
from domain.entities.financial_statement import FinancialStatementEntity
from domain.repositories.financial_statement_repository import (
    IFinancialStatementRepository,
)


class IngestFinancialsUseCase(BaseUseCase[dict, List[FinancialStatementEntity]]):
    def __init__(self, repo: IFinancialStatementRepository):
        super().__init__()
        self.repo = repo

    async def execute(self, payload: dict) -> List[FinancialStatementEntity]:
        """payload: { tax_id, statements: [...] }"""
        tax_id = payload.get("tax_id")
        if not tax_id:
            raise ValueError("tax_id requerido")
        statements: Iterable[dict] = payload.get("statements") or []
        results: List[FinancialStatementEntity] = []
        sales_series: List[float] = []
        for row in statements:
            entity, sales_value = self._build_entity(tax_id, row)
            sales_series.append(sales_value or 0.0)
            results.append(await self.repo.save(entity))  # type: ignore[attr-defined]
        await self._backfill_income_volatility(results, sales_series)
        return results

    async def _backfill_income_volatility(
        self, results: List[FinancialStatementEntity], sales_series: List[float]
    ):
        if len(sales_series) < 2:
            return
        import statistics

        try:
            stdev = statistics.pstdev(sales_series)
            mean = statistics.fmean(sales_series)
            vol = stdev / mean if mean else 0.0
        except Exception:
            vol = 0.0
        norm_vol = max(0.0, min(1.0, 1 - min(1.0, vol)))
        for ent in results:
            ent.income_volatility = norm_vol
            await self.repo.update(ent.id, ent)  # type: ignore[attr-defined]

    def _build_entity(
        self, tax_id: str, row: dict
    ) -> tuple[FinancialStatementEntity, float | None]:
        raw_period = row.get("period")
        if raw_period is None:
            raise ValueError("period requerido en estado financiero")
        period = int(raw_period)
        sales = _to_float(
            row.get("sales") or row.get("net_sales") or row.get("operating_revenue")
        )
        cash_flow = _to_float(row.get("cash_flow") or row.get("operating_cash_flow"))
        assets = _to_float(row.get("assets") or row.get("total_assets"))
        liabilities = _to_float(row.get("liabilities") or row.get("total_liabilities"))
        equity = _to_float(
            row.get("equity") or (assets - liabilities)
            if (assets is not None and liabilities is not None)
            else None
        )
        operating_income = _to_float(row.get("operating_income"))
        op_margin = None
        if sales and operating_income is not None and sales > 0:
            op_margin = max(0.0, min(1.0, operating_income / sales))
        current_assets = _to_float(row.get("current_assets"))
        current_liabilities = _to_float(row.get("current_liabilities"))
        liquidity_ratio = None
        if (
            current_assets is not None
            and current_liabilities
            and current_liabilities > 0
        ):
            liquidity_ratio = min(
                1.0, max(0.0, current_assets / current_liabilities / 3)
            )
        debt_ratio = None
        if liabilities is not None and assets and assets > 0:
            debt_ratio = max(0.0, min(1.0, liabilities / assets))
        entity = FinancialStatementEntity(
            id=row.get("id") or str(uuid.uuid4()),
            tax_id=tax_id,
            period=period,
            source_file_id=row.get("source_file_id"),
            sales=sales,
            cash_flow=cash_flow,
            assets=assets,
            liabilities=liabilities,
            equity=equity,
            op_margin=op_margin,
            liquidity_ratio=liquidity_ratio,
            debt_ratio=debt_ratio,
            income_volatility=None,
            raw_extraction_meta={
                k: str(v) for k, v in row.items() if k not in {"sales", "cash_flow"}
            },
        )
        return entity, sales


def _to_float(v):
    try:
        if v is None:
            return None
        return float(v)
    except (TypeError, ValueError):
        return None


__all__ = ["IngestFinancialsUseCase"]
