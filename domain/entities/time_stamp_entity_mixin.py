from datetime import datetime
from typing import Optional


class TimeStampEntityMixin:
    def __init__(
        self,
        created_at: Optional[datetime],
        updated_at: Optional[datetime],
    ):
        self.created_at = created_at
        self.updated_at = updated_at
