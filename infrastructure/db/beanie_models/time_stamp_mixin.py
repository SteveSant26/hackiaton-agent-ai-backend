from __future__ import annotations
from beanie import Document
from datetime import datetime
from typing import Optional


class TimeStampMixin(Document):
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
