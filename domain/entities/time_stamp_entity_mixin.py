from datetime import datetime
from typing import Optional


class TimeStampEntityMixin:
    def __init__(
        self,
        created_at: Optional[datetime],
    ):
        self.created_at = created_at
