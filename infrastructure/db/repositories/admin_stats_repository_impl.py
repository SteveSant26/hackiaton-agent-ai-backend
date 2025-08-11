from __future__ import annotations

import datetime
from collections import defaultdict
from typing import Dict, List

from domain.repositories.admin_stats_repository import (
    AdminStats,
    IAdminStatsRepository,
    TimeSeriesPoint,
)
from domain.repositories import (
    IAgentRepository,
    IFileRepository,
    IUserRepository,
)


def _day_key(dt: datetime.datetime | None) -> str:
    if not dt:
        return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d")
    return dt.astimezone(datetime.timezone.utc).strftime("%Y-%m-%d")


class BeanieAdminStatsRepository(IAdminStatsRepository):
    def __init__(
        self,
        user_repo: IUserRepository,
        agent_repo: IAgentRepository,
        file_repo: IFileRepository,
    ):
        # Repositorios inyectados (no crear instancias aquí para respetar DI)
        self.user_repo = user_repo
        self.agent_repo = agent_repo
        self.file_repo = file_repo

    async def get_stats(self, days: int = 30) -> AdminStats:
        since = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(
            days=days
        )

        # Counts via repositories
        total_users = await self.user_repo.count_all()
        total_sessions = await self.agent_repo.count_sessions()
        total_messages = await self.agent_repo.count_messages()
        total_files = await self.file_repo.count_all()

        # Files breakdown (iterate all files; using epoch start to include all with created_at)
        file_type_counts: Dict[str, int] = {}
        epoch = datetime.datetime.fromtimestamp(0, datetime.timezone.utc)
        for f in await self.file_repo.list_created_since(epoch):
            t = getattr(f, "type_file", None) or "other"
            file_type_counts[t] = file_type_counts.get(t, 0) + 1

        # Time series (last N days) using creation dates
        users_ts: Dict[str, int] = defaultdict(int)
        sessions_ts: Dict[str, int] = defaultdict(int)
        messages_ts: Dict[str, int] = defaultdict(int)
        files_ts: Dict[str, int] = defaultdict(int)

        for u in await self.user_repo.list_created_since(since):
            users_ts[_day_key(getattr(u, "created_at", None))] += 1
        for s in await self.agent_repo.list_sessions_created_since(since):
            sessions_ts[_day_key(getattr(s, "created_at", None))] += 1
        for m in await self.agent_repo.list_messages_created_since(since):
            messages_ts[_day_key(getattr(m, "created_at", None))] += 1
        for f in await self.file_repo.list_created_since(since):
            files_ts[_day_key(getattr(f, "created_at", None))] += 1

        def _to_series(d: Dict[str, int]) -> List[TimeSeriesPoint]:
            return [
                {"date": k, "count": v}
                for k, v in sorted(d.items(), key=lambda x: x[0])
            ]

        return {
            "totals": {
                "users": int(total_users or 0),
                "sessions": int(total_sessions or 0),
                "messages": int(total_messages or 0),
                "files": int(total_files or 0),
            },
            "files_breakdown": file_type_counts,
            "timeseries": {
                "users": _to_series(users_ts),
                "sessions": _to_series(sessions_ts),
                "messages": _to_series(messages_ts),
                "files": _to_series(files_ts),
            },
        }
