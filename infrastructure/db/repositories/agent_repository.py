from __future__ import annotations

"""Beanie implementation of agent repository (sessions & messages)."""

import datetime
from typing import List

import infrastructure.db.beanie_state as beanie_state
from application.mappers.persistence.agent_persistence_mapper import (
    AgentMessagePersistenceMapper,
    AgentSessionPersistenceMapper,
)
from domain.entities.agent.agent_message import AgentMessageEntity
from domain.entities.agent.agent_session import AgentSessionEntity
from domain.exceptions import DomainException
from domain.repositories.agent_repository import IAgentRepository
from infrastructure.db.beanie_models.agent_message_document import AgentMessageDocument
from infrastructure.db.beanie_models.agent_session_document import AgentSessionDocument

DB_NOT_INITIALIZED_MSG = "Database not initialized"


class BeanieAgentRepository(IAgentRepository):
    def __init__(self):
        self.session_mapper = AgentSessionPersistenceMapper()
        self.message_mapper = AgentMessagePersistenceMapper()

    async def get_session(self, session_id: str) -> AgentSessionEntity | None:
        """Obtiene una sesión por session_id sin crearla. Se usa para endpoints que solo consultan meta.

        No se añade a la interfaz para no romper dependencias existentes; es auxiliar.
        """
        if not beanie_state.beanie_initialized:
            raise DomainException(DB_NOT_INITIALIZED_MSG, 503, "database_unavailable")
        doc = await AgentSessionDocument.find_one({"session_id": session_id})
        if not doc:
            return None
        return self.session_mapper.to_entity(doc)

    async def get_or_create_session(
        self, user_id: str, session_id: str, title: str | None = None
    ) -> AgentSessionEntity:
        if not beanie_state.beanie_initialized:
            raise DomainException(DB_NOT_INITIALIZED_MSG, 503, "database_unavailable")
        existing = await AgentSessionDocument.find_one(
            {"user_id": user_id, "session_id": session_id}
        )
        if existing:
            return self.session_mapper.to_entity(existing)
        now = datetime.datetime.now(datetime.timezone.utc)
        doc = AgentSessionDocument(
            user_id=user_id,
            session_id=session_id,
            title=title,
            created_at=now,
            updated_at=now,
        )
        await doc.insert()
        return self.session_mapper.to_entity(doc)

    async def list_sessions(self, user_id: str) -> List[AgentSessionEntity]:
        if not beanie_state.beanie_initialized:
            raise DomainException(DB_NOT_INITIALIZED_MSG, 503, "database_unavailable")
        docs = (
            await AgentSessionDocument.find({"user_id": user_id, "archived": False})
            .sort(("updated_at", -1))  # type: ignore
            .to_list()
        )
        return [self.session_mapper.to_entity(d) for d in docs]

    async def delete_session(self, user_id: str, session_id: str) -> None:
        if not beanie_state.beanie_initialized:
            raise DomainException(DB_NOT_INITIALIZED_MSG, 503, "database_unavailable")
        doc = await AgentSessionDocument.find_one(
            {"user_id": user_id, "session_id": session_id}
        )
        if doc:
            await doc.delete()

    async def add_message(self, message: AgentMessageEntity) -> AgentMessageEntity:
        if not beanie_state.beanie_initialized:
            raise DomainException(DB_NOT_INITIALIZED_MSG, 503, "database_unavailable")
        # ensure session exists (defensive)
        await self.get_or_create_session(
            user_id=message.user_id, session_id=message.session_id
        )
        doc = self.message_mapper.to_document(message)
        if doc.created_at is None:  # fallback
            doc.created_at = datetime.datetime.now(datetime.timezone.utc)
        await doc.insert()
        # touch session updated_at
        session_doc = await AgentSessionDocument.find_one(
            {"user_id": message.user_id, "session_id": message.session_id}
        )
        if session_doc:  # pragma: no branch - simple touch
            session_doc.updated_at = datetime.datetime.now(datetime.timezone.utc)
            await session_doc.save()
        return self.message_mapper.to_entity(doc)

    async def list_messages(
        self, user_id: str, session_id: str, limit: int = 50
    ) -> List[AgentMessageEntity]:
        if not beanie_state.beanie_initialized:
            raise DomainException(DB_NOT_INITIALIZED_MSG, 503, "database_unavailable")
        docs = (
            await AgentMessageDocument.find(
                {"user_id": user_id, "session_id": session_id}
            )
            .sort(("created_at", -1)) # type: ignore
            .limit(limit)
            .to_list()
        )
        # reverse to chronological
        return [self.message_mapper.to_entity(d) for d in docs][::-1]

    async def clear_session(self, user_id: str, session_id: str) -> None:
        if not beanie_state.beanie_initialized:
            raise DomainException(DB_NOT_INITIALIZED_MSG, 503, "database_unavailable")
        await AgentMessageDocument.find(
            {"user_id": user_id, "session_id": session_id}
        ).delete_many()
        session_doc = await AgentSessionDocument.find_one(
            {"user_id": user_id, "session_id": session_id}
        )
        if session_doc:
            session_doc.updated_at = datetime.datetime.now(datetime.timezone.utc)
            await session_doc.save()

    async def update_session(
        self,
        user_id: str,
        session_id: str,
        *,
        reset_summary: bool = False,
        summary_override: str | None = None,
    ) -> AgentSessionEntity:
        if not beanie_state.beanie_initialized:
            raise DomainException(DB_NOT_INITIALIZED_MSG, 503, "database_unavailable")
        doc = await AgentSessionDocument.find_one(
            {"user_id": user_id, "session_id": session_id}
        )
        if not doc:
            raise DomainException("Sesión no encontrada", 404, "session_not_found")
        updated = False
        if reset_summary:
            doc.summary = None
            updated = True
        if summary_override is not None:
            doc.summary = summary_override[:4000]
            updated = True
        if updated:
            doc.updated_at = datetime.datetime.now(datetime.timezone.utc)
            await doc.save()
        return AgentSessionEntity(
            session_id=doc.session_id,
            user_id=doc.user_id,
            title=doc.title,
            created_at=doc.created_at,
            updated_at=doc.updated_at,
            archived=doc.archived,
            summary=getattr(doc, "summary", None),
        )
