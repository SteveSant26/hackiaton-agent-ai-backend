from application.mixins.logging_mixin import LoggingMixin
from domain.entities.agent.agent_message import AgentMessageEntity
from domain.entities.agent.agent_session import AgentSessionEntity
from infrastructure.db.beanie_models.agent_message_document import \
    AgentMessageDocument
from infrastructure.db.beanie_models.agent_session_document import \
    AgentSessionDocument


class AgentSessionPersistenceMapper(LoggingMixin):
    def to_entity(self, doc: AgentSessionDocument) -> AgentSessionEntity:
        return AgentSessionEntity(
            session_id=doc.session_id,
            user_id=doc.user_id,
            title=doc.title,
            created_at=doc.created_at,
            updated_at=doc.updated_at,
            archived=doc.archived,
            summary=getattr(doc, "summary", None),
            persona=getattr(doc, "persona", None),
        )

    def to_document(self, entity: AgentSessionEntity) -> AgentSessionDocument:
        return AgentSessionDocument(
            session_id=entity.session_id,
            user_id=entity.user_id,
            title=entity.title,
            created_at=entity.created_at,
            updated_at=entity.updated_at,
            archived=entity.archived,
            summary=entity.summary,
            persona=entity.persona,
        )


class AgentMessagePersistenceMapper(LoggingMixin):
    def to_entity(self, doc: AgentMessageDocument) -> AgentMessageEntity:
        return AgentMessageEntity(
            message_id=str(doc.id),
            session_id=doc.session_id,
            user_id=doc.user_id,
            role=doc.role,
            content=doc.content,
            created_at=doc.created_at,
            file_ids=list(doc.file_ids),
            model=doc.model,
            tokens_prompt=doc.tokens_prompt,
            tokens_completion=doc.tokens_completion,
        )

    def to_document(self, entity: AgentMessageEntity) -> AgentMessageDocument:
        return AgentMessageDocument(
            session_id=entity.session_id,
            user_id=entity.user_id,
            role=entity.role,
            content=entity.content,
            created_at=entity.created_at,
            file_ids=entity.file_ids,
            model=entity.model,
            tokens_prompt=entity.tokens_prompt,
            tokens_completion=entity.tokens_completion,
        )
