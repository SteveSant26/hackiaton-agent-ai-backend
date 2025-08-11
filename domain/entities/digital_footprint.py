from __future__ import annotations

from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, Field


class DigitalFootprintEntity(BaseModel):
    id: str
    tax_id: str
    snapshot_at: datetime = Field(default_factory=datetime.utcnow)
    platform: str = Field(..., description="e.g. google_business, facebook_page")
    follower_count: Optional[int] = None
    post_frequency: Optional[float] = Field(
        default=None, description="Posts por semana (se normaliza más adelante)"
    )
    avg_rating: Optional[float] = Field(default=None, description="1-5 scale")
    review_count: Optional[int] = None
    review_texts: List[str] = Field(default_factory=list)
    last_90d_activity: Optional[int] = None
    missing: bool = Field(default=False, description="True si no se pudo recuperar datos")
