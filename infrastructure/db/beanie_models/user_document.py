from __future__ import annotations

from .time_stamp_mixin import TimeStampMixin


class UserDocument(TimeStampMixin):
    email: str
    hashed_password: str

    class Settings:
        name = "users"
