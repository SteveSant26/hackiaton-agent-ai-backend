from pydantic import BaseModel

from .constants import NO_DATA


class RawValues(BaseModel):
    sales: str = NO_DATA
    cash_flow: str = NO_DATA
    assets: str = NO_DATA
    liabilities: str = NO_DATA
