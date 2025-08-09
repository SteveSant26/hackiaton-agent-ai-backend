from pydantic import BaseModel, Field
from typing import Optional, Dict



class FinanceEntity(BaseModel):
    tax_id: str
    period: int
    sales: Optional[float]
    net_income: Optional[float]
    current_assets: Optional[float]
    current_liabilities: Optional[float]
    total_assets: Optional[float]
    total_liabilities: Optional[float]
    equity: Optional[float]
    cash_flow: Optional[float]
    ratios: Dict[str, Optional[float]] = Field(default_factory=dict)
    source_url: Optional[str]
