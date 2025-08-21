"""Session management components for agent use cases."""

from __future__ import annotations

import uuid
from typing import Optional
from application.mixins.logging_mixin import LoggingMixin
from domain.entities.agent.agent_session import AgentSessionEntity
from domain.repositories.agent_repository import IAgentRepository
from domain.repositories.file_repository import IFileRepository


class SessionManager(LoggingMixin):
    """Handles agent session management and file operations."""
    
    def __init__(
        self,
        agent_repository: IAgentRepository,
        file_repository: Optional[IFileRepository] = None,
    ):
        self.agent_repository = agent_repository
        self.file_repository = file_repository

    async def get_or_create_session(
        self, user_id: str, session_id: Optional[str]
    ) -> AgentSessionEntity:
        """Get existing session or create a new one."""
        if session_id is None:
            session_id = uuid.uuid4().hex
            
        self.logger.debug(
            "[get_session] resolving_session user_id=%s session_id=%s",
            user_id,
            session_id,
        )
        
        sess = await self.agent_repository.get_or_create_session(
            user_id=user_id, session_id=session_id
        )
        
        self.logger.debug(
            "[get_session] resolved session_id=%s title_len=%s",
            sess.session_id,
            len(getattr(sess, "title", "") or ""),
        )
        return sess

    async def refresh_session_title(
        self, session: AgentSessionEntity
    ) -> Optional[str]:
        """Refresh session title from repository."""
        title = session.title
        try:
            refreshed = await self.agent_repository.get_session(session.session_id)
            if refreshed and getattr(refreshed, "title", None):
                title = refreshed.title
                self.logger.debug(
                    "[refresh_title] new_title_len=%s", len(title or "")
                )
        except Exception:
            self.logger.exception(
                "[refresh_title] failed session_id=%s", session.session_id
            )
        return title

    async def mark_files_usage(
        self, user_id: str, session: AgentSessionEntity, file_ids: Optional[list[str]]
    ) -> None:
        """Mark files as used in session for tracking."""
        if not file_ids or not self.file_repository:
            return
            
        # NOTE: Session usage tracking is not currently implemented
        # as the file repository interface doesn't include this functionality
        self.logger.debug(
            "[mark_file_usage] tracking not implemented session_id=%s file_count=%s",
            session.session_id,
            len(file_ids or []),
        )

    async def user_owns_file(self, user_id: str, file_id: str) -> bool:
        """Verify file ownership using repository."""
        if not self.file_repository:
            return False
            
        try:
            entity = await self.file_repository.get_file_by_id(file_id)
            if not entity:
                self.logger.warning(
                    "[user_owns_file] file_not_found file_id=%s user_id=%s",
                    file_id,
                    user_id,
                )
                return False
            return str(getattr(entity, "owner_id", "")) == str(user_id)
        except Exception:
            self.logger.exception(
                "[user_owns_file] error file_id=%s user_id=%s",
                file_id,
                user_id,
                exc_info=True,
            )
            return False
