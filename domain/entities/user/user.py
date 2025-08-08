"""Entidad de dominio para usuarios."""

from datetime import datetime
from typing import Optional


from ..time_stamp_entity_mixin import TimeStampEntityMixin


class UserEntity(TimeStampEntityMixin):
    """Entidad de dominio para usuarios."""

    def __init__(
        self,
        user_id: Optional[str],
        email: str,
        hashed_password: str,
        created_at: Optional[datetime] = None,
        updated_at: Optional[datetime] = None,
    ):
        super().__init__(created_at, updated_at)

        self.user_id = user_id
        self.email = email
        self.hashed_password = hashed_password

    def __repr__(self):
        return f"UserEntity(user_id={self.user_id}, email={self.email})"
