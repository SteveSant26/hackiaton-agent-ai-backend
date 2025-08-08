from __future__ import annotations
from beanie import Document
import datetime
from typing import Optional
from pydantic import Field


default_time = lambda: datetime.datetime.now(datetime.timezone.utc)

class TimeStampMixin(Document):
    created_at: Optional[datetime.datetime] = Field(
        default_factory=default_time
    )
