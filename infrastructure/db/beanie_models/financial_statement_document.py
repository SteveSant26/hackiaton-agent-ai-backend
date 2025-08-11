from __future__ import annotations
from beanie import Indexed
from .time_stamp_mixin import TimeStampMixin

class FinancialStatementDocument(TimeStampMixin):
    tax_id: str = Indexed()
    period: int = Indexed()
    sales: float | None = None
    cash_flow: float | None = None
    assets: float | None = None
    liabilities: float | None = None
    equity: float | None = None
    op_margin: float | None = None
    liquidity_ratio: float | None = None
    debt_ratio: float | None = None
    income_volatility: float | None = None
    source_file_id: str | None = None

    class Settings:
        name = "financial_statements"
