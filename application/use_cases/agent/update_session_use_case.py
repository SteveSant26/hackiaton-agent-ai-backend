from __future__ import annotations

from application.use_cases.base_use_case import BaseUseCase
from domain.exceptions import DomainException
from domain.repositories.agent_repository import IAgentRepository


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
        # Forzamos ignorar cualquier modificación de persona: siempre se usará la default.
        entity = await self.agent_repository.update_session(
            user_id=user_id,
            session_id=session_id,
            persona=None,  # se ignora
            reset_summary=reset_summary,
            summary_override=summary_override,
        )
        # No exponemos persona almacenada (si existe) para enfatizar que es fija.
        from infrastructure.core.settings_config import settings
        fixed_persona = settings.agent_settings.default_persona
        return {
            "session_id": entity.session_id,
            "persona": fixed_persona,
            "summary": entity.summary,
            "updated_at": entity.updated_at.isoformat(),
        }
