from __future__ import annotations

from datetime import date
from typing import Dict, Optional

from pydantic import BaseModel, Field


class FinancialStatementEntity(BaseModel):
    """Estado financiero parseado normalizado (una fila por periodo)."""

    id: str
    tax_id: str
    period: int = Field(..., description="Fiscal year (YYYY)")
    source_file_id: Optional[str] = None
    sales: Optional[float] = None
    cash_flow: Optional[float] = None
    assets: Optional[float] = None
    liabilities: Optional[float] = None
    equity: Optional[float] = None
    op_margin: Optional[float] = None
    liquidity_ratio: Optional[float] = None
    debt_ratio: Optional[float] = None
    income_volatility: Optional[float] = None
    extracted_at: date = Field(default_factory=date.today)
    raw_extraction_meta: Dict[str, str] = Field(default_factory=dict)
