from __future__ import annotations

from application.use_cases.base_use_case import BaseUseCase
from domain.repositories.agent_repository import IAgentRepository


class ListAgentSessionsUseCase(BaseUseCase):
    def __init__(self, agent_repository: IAgentRepository):
        super().__init__()
        self.agent_repository = agent_repository

    async def execute(self, *, user_id: str) -> list[dict]:
        sessions = await self.agent_repository.list_sessions(user_id)
        return [
            {
                "session_id": s.session_id,
                "title": s.title,
                "created_at": s.created_at.isoformat(),
                "updated_at": s.updated_at.isoformat(),
            }
            for s in sessions
        ]
