from __future__ import annotations

import datetime
from typing import Optional

from beanie import Document
from pydantic import Field


def _now():
    return datetime.datetime.now(datetime.timezone.utc)


class AgentSessionDocument(Document):
    user_id: str
    session_id: str = Field(..., description="External session identifier")
    title: Optional[str] = None
    created_at: datetime.datetime = Field(default_factory=_now)
    updated_at: datetime.datetime = Field(default_factory=_now)
    archived: bool = False
    summary: Optional[str] = Field(
        default=None, description="Resumen incremental de la conversación"
    )
    persona: Optional[str] = Field(
        default=None, description="System prompt / persona específica de la sesión"
    )

    class Settings:
        name = "agent_sessions"
        indexes = ["user_id", "session_id"]

    async def touch(self):
        self.updated_at = _now()
        await self.save()
