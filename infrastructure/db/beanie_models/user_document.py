from __future__ import annotations

import datetime
from typing import Optional

from pydantic import Field, validator

from domain.enums.user_roles import UserRole

from .time_stamp_mixin import TimeStampMixin


class UserDocument(TimeStampMixin):
    email: str
    username: Optional[str] = None
    hashed_password: str
    role: UserRole = Field(default=UserRole.USER)
    created_at: datetime.datetime | None = Field(
        default_factory=lambda: datetime.datetime.now(datetime.timezone.utc)
    )

    @classmethod
    def __get_validators__(cls):
        yield cls.validate_role

    @classmethod
    def validate_role(cls, v):
        if v is None:
            return UserRole.USER
        return v

    class Settings:
        name = "users"
