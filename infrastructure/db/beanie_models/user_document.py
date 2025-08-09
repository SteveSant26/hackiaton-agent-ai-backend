from __future__ import annotations

from .time_stamp_mixin import TimeStampMixin
import datetime
from pydantic import Field


class UserDocument(TimeStampMixin):
    email: str
    hashed_password: str
    # Redefinir explícitamente para asegurar que Beanie aplique el default
    created_at: datetime.datetime | None = Field(
        default_factory=lambda: datetime.datetime.now(datetime.timezone.utc)
    )

    class Settings:
        name = "users"
