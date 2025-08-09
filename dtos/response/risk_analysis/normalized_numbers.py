from pydantic import BaseModel
from typing import Optional


class NormalizedNumbers(BaseModel):
    sales_usd: Optional[float] = None
    cash_flow_usd: Optional[float] = None
    assets_usd: Optional[float] = None
    liabilities_usd: Optional[float] = None
