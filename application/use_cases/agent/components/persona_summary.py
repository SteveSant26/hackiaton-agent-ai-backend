from __future__ import annotations
from typing import Tuple
from application.prompts.agent_persona_propmt import DEFAULT_AGENT_PERSONA
from domain.entities.agent.agent_session import AgentSessionEntity


def resolve_persona_and_summary(
    session: AgentSessionEntity
) -> Tuple[str, str]:
    """Always return default persona and current summary (persona persistence removed)."""
    return DEFAULT_AGENT_PERSONA, session.summary or ""
