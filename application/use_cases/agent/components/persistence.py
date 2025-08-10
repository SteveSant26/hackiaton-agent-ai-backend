from __future__ import annotations

import datetime
from typing import Any

from bson import ObjectId

from domain.entities.agent.agent_message import AgentMessageEntity
from domain.enums.conversation_roles import ConversationRole
from infrastructure.db.beanie_models.file_document import FileDocument


async def persist_user_message(
    logger, repository, session_id: str, user_id: str, content: str, file_ids
):
    logger.debug(
        "[persist_user_message] session_id=%s content_len=%s file_ids=%s",
        session_id,
        len(content or ""),
        len(file_ids or []),
    )
    entity = AgentMessageEntity(
        message_id=None,
        session_id=session_id,
        user_id=user_id,
        role=ConversationRole.USER,
        content=content,
        created_at=datetime.datetime.now(datetime.timezone.utc),
        file_ids=file_ids,
    )
    saved = await repository.add_message(entity)
    logger.debug(
        "[persist_user_message] saved id=%s created_at=%s",
        saved.message_id,
        saved.created_at,
    )
    return saved


async def persist_agent_message(
    logger, repository, session_id: str, user_id: str, content: str
):
    logger.debug(
        "[persist_agent_message] session_id=%s content_len=%s",
        session_id,
        len(content or ""),
    )
    entity = AgentMessageEntity(
        message_id=None,
        session_id=session_id,
        user_id=user_id,
        role=ConversationRole.AGENT,
        content=content,
        created_at=datetime.datetime.now(datetime.timezone.utc),
        file_ids=[],
    )
    saved = await repository.add_message(entity)
    logger.debug(
        "[persist_agent_message] saved id=%s created_at=%s",
        saved.message_id,
        saved.created_at,
    )
    return saved


async def user_owns_file(logger, user_id: str, file_id: str) -> bool:
    try:
        user_obj_id = (
            ObjectId(user_id) if not isinstance(user_id, ObjectId) else user_id
        )
        file_obj_id = (
            ObjectId(file_id) if not isinstance(file_id, ObjectId) else file_id
        )
        doc = await FileDocument.find_one(FileDocument.file_id == file_obj_id)
        if not doc:
            logger.warning(
                "[user_owns_file] file_not_found file_id=%s user_id=%s",
                file_id,
                user_id,
            )
            return False
        return doc.owner_id == user_obj_id
    except Exception:  # pragma: no cover
        logger.exception(
            "[user_owns_file] error file_id=%s user_id=%s",
            file_id,
            user_id,
            exc_info=True,
        )
        return False


__all__ = [
    "persist_user_message",
    "persist_agent_message",
    "user_owns_file",
]
