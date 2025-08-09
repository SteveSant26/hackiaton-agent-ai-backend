from dataclasses import dataclass
from datetime import datetime
from typing import List, Optional

from domain.enums.conversation_roles import ConversationRole


@dataclass
class AgentMessageEntity:
    message_id: str | None
    session_id: str
    user_id: str
    role: ConversationRole
    content: str
    created_at: datetime
    file_ids: List[str]
    model: Optional[str] = None
    tokens_prompt: Optional[int] = None
    tokens_completion: Optional[int] = None
