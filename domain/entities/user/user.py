from datetime import datetime
from typing import Optional

from domain.enums import UserRole

from ..time_stamp_entity_mixin import TimeStampEntityMixin


class UserEntity(TimeStampEntityMixin):
    """Entidad de dominio para usuarios."""

    def __init__(
        self,
        user_id: Optional[str],
        username: str,
        email: str,
        role: UserRole,
        hashed_password: str,
        created_at: Optional[datetime] = None,
    ):
        super().__init__(created_at)

        self.user_id = user_id
        self.username = username
        self.email = email
        self.role = role
        self.hashed_password = hashed_password

    def __repr__(self):
        return (
            f"UserEntity(user_id={self.user_id}, email={self.email}, role={self.role})"
        )
