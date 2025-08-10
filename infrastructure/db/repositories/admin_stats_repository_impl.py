from __future__ import annotations

import datetime
from collections import Counter, defaultdict
from typing import Dict, List

from beanie import PydanticObjectId

from domain.repositories.admin_stats_repository import (
    AdminStats,
    IAdminStatsRepository,
    TimeSeriesPoint,
)
from infrastructure.db.beanie_models.agent_message_document import (
    AgentMessageDocument,
)
from infrastructure.db.beanie_models.agent_session_document import (
    AgentSessionDocument,
)
from infrastructure.db.beanie_models.file_document import FileDocument
from infrastructure.db.beanie_models.user_document import UserDocument


def _day_key(dt: datetime.datetime | None) -> str:
    if not dt:
        return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d")
    return dt.astimezone(datetime.timezone.utc).strftime("%Y-%m-%d")


class BeanieAdminStatsRepository(IAdminStatsRepository):
    async def get_stats(self, days: int = 30) -> AdminStats:
        since = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(
            days=days
        )

        # counts
        total_users = await UserDocument.find({}).count()
        total_sessions = await AgentSessionDocument.find({}).count()
        total_messages = await AgentMessageDocument.find({}).count()
        total_files = await FileDocument.find({}).count()

        # files breakdown
        file_type_counts: Dict[str, int] = {}
        async for doc in FileDocument.find({}):
            t = doc.type_file or "other"
            file_type_counts[t] = file_type_counts.get(t, 0) + 1

        # time series (last N days)
        users_ts: Dict[str, int] = defaultdict(int)
        sessions_ts: Dict[str, int] = defaultdict(int)
        messages_ts: Dict[str, int] = defaultdict(int)
        files_ts: Dict[str, int] = defaultdict(int)

        async for u in UserDocument.find({"created_at": {"$gte": since}}):
            users_ts[_day_key(u.created_at)] += 1
        async for s in AgentSessionDocument.find({"created_at": {"$gte": since}}):
            sessions_ts[_day_key(s.created_at)] += 1
        async for m in AgentMessageDocument.find({"created_at": {"$gte": since}}):
            messages_ts[_day_key(m.created_at)] += 1
        async for f in FileDocument.find({"created_at": {"$gte": since}}):
            files_ts[_day_key(f.created_at)] += 1

        def _to_series(d: Dict[str, int]) -> List[TimeSeriesPoint]:
            return [
                {"date": k, "count": v} for k, v in sorted(d.items(), key=lambda x: x[0])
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
