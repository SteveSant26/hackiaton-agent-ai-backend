from abc import ABC, abstractmethod
from typing import List, Optional
import datetime

from domain.entities.agent.agent_message import AgentMessageEntity
from domain.entities.agent.agent_session import AgentSessionEntity


class IAgentRepository(ABC):
    @abstractmethod
    async def get_session(self, session_id: str) -> AgentSessionEntity | None: ...
    @abstractmethod
    async def get_or_create_session(
        self, user_id: str, session_id: str, title: str | None = None
    ) -> AgentSessionEntity: ...

    @abstractmethod
    async def list_sessions(self, user_id: str) -> List[AgentSessionEntity]: ...

    @abstractmethod
    async def delete_session(self, user_id: str, session_id: str) -> None: ...

    @abstractmethod
    async def add_message(self, message: AgentMessageEntity) -> AgentMessageEntity: ...

    @abstractmethod
    async def list_messages(
        self, user_id: str, session_id: str, limit: Optional[int] = 50
    ) -> List[AgentMessageEntity]: ...

    @abstractmethod
    async def clear_session(self, user_id: str, session_id: str) -> None: ...

    @abstractmethod
    async def update_session(
        self,
        user_id: str,
        session_id: str,
        *,
        reset_summary: bool = False,
        summary_override: str | None = None,
        title_override: str | None = None,
    ) -> AgentSessionEntity: ...

    # Stats-oriented helpers
    @abstractmethod
    async def count_sessions(self) -> int: ...

    @abstractmethod
    async def count_messages(self) -> int: ...

    @abstractmethod
    async def list_sessions_created_since(self, since: datetime.datetime) -> List[AgentSessionEntity]: ...

    @abstractmethod
    async def list_messages_created_since(self, since: datetime.datetime) -> List[AgentMessageEntity]: ...
