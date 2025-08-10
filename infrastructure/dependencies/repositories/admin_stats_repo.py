from __future__ import annotations

from typing import Optional

from domain.repositories.admin_stats_repository import IAdminStatsRepository
from infrastructure.db.repositories.admin_stats_repository_impl import (
    BeanieAdminStatsRepository,
)

_repo: Optional[IAdminStatsRepository] = None


def get_admin_stats_repository() -> IAdminStatsRepository:
    global _repo
    if _repo is None:
        _repo = BeanieAdminStatsRepository()
    return _repo


__all__ = ["get_admin_stats_repository"]
