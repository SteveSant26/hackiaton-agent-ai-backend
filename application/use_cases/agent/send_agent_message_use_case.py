from __future__ import annotations

import datetime
import uuid
from typing import List, Optional

from application.use_cases.base_use_case import BaseUseCase
from domain.entities.agent.agent_message import AgentMessageEntity
from domain.entities.agent.agent_session import AgentSessionEntity
from domain.repositories.agent_repository import IAgentRepository
from domain.exceptions import DomainException

try:  # optional langchain import
    from langchain_openai import ChatOpenAI  # type: ignore
except Exception:  # pragma: no cover
    ChatOpenAI = None  # type: ignore


class SendAgentMessageUseCase(BaseUseCase):
    def __init__(self, agent_repository: IAgentRepository, openai_model: str = "gpt-4o-mini"):
        super().__init__()
        self.agent_repository = agent_repository
        self.openai_model = openai_model

    async def execute(
        self,
        *,
        user_id: str,
        content: str,
        session_id: Optional[str] = None,
        file_ids: Optional[List[str]] = None,
    ) -> dict:
        if not content or not content.strip():
            raise DomainException("Mensaje vacío", 400, "empty_message")
        if session_id is None:
            session_id = uuid.uuid4().hex
        # Ensure session
        session: AgentSessionEntity = await self.agent_repository.get_or_create_session(
            user_id=user_id, session_id=session_id
        )
        # Persist user message
        user_msg_entity = AgentMessageEntity(
            message_id=None,
            session_id=session.session_id,
            user_id=user_id,
            role="user",
            content=content,
            created_at=datetime.datetime.now(datetime.timezone.utc),
            file_ids=file_ids or [],
        )
        user_msg_entity = await self.agent_repository.add_message(user_msg_entity)

        # Build simple chat history (last 15 messages)
        history = await self.agent_repository.list_messages(
            user_id=user_id, session_id=session.session_id, limit=30
        )
        # Convert to LangChain messages if available
        response_text = "(LLM no configurado)"
        if ChatOpenAI is not None:
            try:
                llm = ChatOpenAI(model=self.openai_model, temperature=0.2)
                # naive concatenation; could be improved with proper message objects
                joined = "\n".join(
                    [f"{m.role.upper()}: {m.content}" for m in history[-15:]] + [f"USER: {content}"]
                )
                # Single turn call
                response = llm.invoke(joined)
                response_text = getattr(response, "content", str(response))
            except Exception as e:  # pragma: no cover - external service
                response_text = f"Error LLM: {e}"  # degrade gracefully
        else:
            response_text = "Agente no configurado (instala langchain-openai)"

        # Persist agent answer
        agent_msg_entity = AgentMessageEntity(
            message_id=None,
            session_id=session.session_id,
            user_id=user_id,
            role="agent",
            content=response_text,
            created_at=datetime.datetime.now(datetime.timezone.utc),
            file_ids=[],
        )
        agent_msg_entity = await self.agent_repository.add_message(agent_msg_entity)

        return {
            "session_id": session.session_id,
            "user_message": {
                "id": user_msg_entity.message_id,
                "role": user_msg_entity.role,
                "content": user_msg_entity.content,
                "created_at": user_msg_entity.created_at.isoformat(),
                "file_ids": user_msg_entity.file_ids,
            },
            "agent_message": {
                "id": agent_msg_entity.message_id,
                "role": agent_msg_entity.role,
                "content": agent_msg_entity.content,
                "created_at": agent_msg_entity.created_at.isoformat(),
            },
        }
