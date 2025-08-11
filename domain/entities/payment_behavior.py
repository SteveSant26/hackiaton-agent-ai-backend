from __future__ import annotations

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field


class PaymentBehaviorEntity(BaseModel):
    id: str
    tax_id: str
    period_from: datetime
    period_to: datetime
    on_time_payments_score: Optional[float] = Field(default=None, description="0..1")
    on_time_deliveries_score: Optional[float] = Field(default=None, description="0..1")
    source: str = Field(default="simulated")
