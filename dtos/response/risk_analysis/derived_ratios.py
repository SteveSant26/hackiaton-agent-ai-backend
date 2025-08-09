from typing import Optional

from pydantic import BaseModel


class DerivedRatios(BaseModel):
    debt_to_assets: Optional[float] = None
    cash_flow_margin: Optional[float] = None
