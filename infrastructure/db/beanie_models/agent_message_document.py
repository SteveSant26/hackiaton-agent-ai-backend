from __future__ import annotations

import datetime
from typing import List, Literal, Optional

from beanie import Document
from pydantic import Field

from domain.enums.conversation_roles import ConversationRole


def _now():
    return datetime.datetime.now(datetime.timezone.utc)


class AgentMessageDocument(Document):
    session_id: str
    user_id: str
    role: ConversationRole
    content: str
    created_at: datetime.datetime = Field(default_factory=_now)
    file_ids: List[str] = Field(default_factory=list)
    model: Optional[str] = None
    tokens_prompt: Optional[int] = None
    tokens_completion: Optional[int] = None

    class Settings:
        name = "agent_messages"
        indexes = ["session_id", "user_id"]
