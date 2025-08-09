from __future__ import annotations

from domain.enums.user_roles import UserRole

from .time_stamp_mixin import TimeStampMixin
import datetime
from pydantic import Field


class UserDocument(TimeStampMixin):
    email: str
    username: str
    hashed_password: str
    role: UserRole
    # Redefinir explícitamente para asegurar que Beanie aplique el default
    created_at: datetime.datetime | None = Field(
        default_factory=lambda: datetime.datetime.now(datetime.timezone.utc)
    )

    class Settings:
        name = "users"
