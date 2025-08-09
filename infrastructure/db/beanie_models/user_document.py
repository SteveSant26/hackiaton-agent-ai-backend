from __future__ import annotations

import datetime
from typing import Optional

from pydantic import Field

from domain.enums.user_roles import UserRole

from .time_stamp_mixin import TimeStampMixin


class UserDocument(TimeStampMixin):
    email: str
    username: Optional[str]
    hashed_password: str
    role: UserRole = Field(default=UserRole.USER)
    # Redefinir explícitamente para asegurar que Beanie aplique el default
    created_at: datetime.datetime | None = Field(
        default_factory=lambda: datetime.datetime.now(datetime.timezone.utc)
    )

    class Settings:
        name = "users"
