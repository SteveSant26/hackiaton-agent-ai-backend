from __future__ import annotations

from application.use_cases.base_use_case import BaseUseCase
from domain.repositories.agent_repository import IAgentRepository


class ClearAgentSessionUseCase(BaseUseCase):
    def __init__(self, agent_repository: IAgentRepository):
        super().__init__()
        self.agent_repository = agent_repository

    async def execute(self, *, user_id: str, session_id: str) -> dict:
        await self.agent_repository.clear_session(user_id, session_id)
        return {"cleared": True}
