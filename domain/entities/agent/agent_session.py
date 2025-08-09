from dataclasses import dataclass
from datetime import datetime
from typing import Optional


@dataclass
class AgentSessionEntity:
    session_id: str
    user_id: str
    title: Optional[str]
    created_at: datetime
    updated_at: datetime
    archived: bool = False
    summary: Optional[str] = None
    persona: Optional[str] = None
