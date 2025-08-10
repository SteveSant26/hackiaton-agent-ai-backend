from __future__ import annotations

import datetime
from typing import Optional

from beanie import Document
from pydantic import Field

default_time = lambda: datetime.datetime.now(datetime.timezone.utc)


class TimeStampMixin(Document):
    created_at: datetime.datetime | None = Field(
        default_factory=lambda: datetime.datetime.now(datetime.timezone.utc)
    )
