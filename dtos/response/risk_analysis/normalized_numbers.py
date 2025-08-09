from typing import Optional

from pydantic import BaseModel


class NormalizedNumbers(BaseModel):
    sales_usd: Optional[float] = None
    cash_flow_usd: Optional[float] = None
    assets_usd: Optional[float] = None
    liabilities_usd: Optional[float] = None
