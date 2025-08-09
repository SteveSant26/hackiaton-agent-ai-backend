from __future__ import annotations

from application.use_cases.base_use_case import BaseUseCase
from domain.repositories.agent_repository import IAgentRepository
from domain.exceptions import DomainException


class UpdateAgentSessionUseCase(BaseUseCase):
    def __init__(self, agent_repository: IAgentRepository):
        super().__init__()
        self.agent_repository = agent_repository

    async def execute(
        self,
        *,
        user_id: str,
        session_id: str,
        persona: str | None = None,
        reset_summary: bool = False,
        summary_override: str | None = None,
    ) -> dict:
        if not session_id:
            raise DomainException("session_id requerido", 400, "session_id_required")
        entity = await self.agent_repository.update_session(
            user_id=user_id,
            session_id=session_id,
            persona=persona,
            reset_summary=reset_summary,
            summary_override=summary_override,
        )
        return {
            "session_id": entity.session_id,
            "persona": entity.persona,
            "summary": entity.summary,
            "updated_at": entity.updated_at.isoformat(),
        }
