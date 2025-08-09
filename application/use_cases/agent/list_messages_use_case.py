from __future__ import annotations

from application.use_cases.base_use_case import BaseUseCase
from domain.repositories.agent_repository import IAgentRepository


class ListAgentMessagesUseCase(BaseUseCase):
    def __init__(self, agent_repository: IAgentRepository):
        super().__init__()
        self.agent_repository = agent_repository

    async def execute(
        self, *, user_id: str, session_id: str, limit: int = 50
    ) -> list[dict]:
        messages = await self.agent_repository.list_messages(user_id, session_id, limit)
        return [
            {
                "id": m.message_id,
                "role": m.role,
                "content": m.content,
                "created_at": m.created_at.isoformat(),
                "file_ids": m.file_ids,
            }
            for m in messages
        ]
