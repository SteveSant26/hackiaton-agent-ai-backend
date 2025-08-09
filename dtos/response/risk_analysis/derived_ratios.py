from pydantic import BaseModel
from typing import Optional


class DerivedRatios(BaseModel):
    debt_to_assets: Optional[float] = None
    cash_flow_margin: Optional[float] = None
