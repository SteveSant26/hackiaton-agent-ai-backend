from __future__ import annotations

from application.use_cases.base_use_case import BaseUseCase
from domain.repositories.agent_repository import IAgentRepository
from domain.entities.agent.agent_session import AgentSessionEntity


class ListAgentSessionsUseCase(BaseUseCase):
    def __init__(self, agent_repository: IAgentRepository):
        super().__init__()
        self.agent_repository = agent_repository

    async def execute(self, *, user_id: str) -> list[AgentSessionEntity]:
        """
        Return raw session entities. Mapping to response models happens in the API route.
        This avoids attribute/key mismatches and preserves optional fields (persona/summary).
        """
        sessions = await self.agent_repository.list_sessions(user_id)
        return sessions
