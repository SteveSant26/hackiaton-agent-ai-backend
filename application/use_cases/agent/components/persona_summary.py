from __future__ import annotations
from typing import Tuple
from domain.entities.agent.agent_session import AgentSessionEntity


def resolve_persona_and_summary(session: AgentSessionEntity, agent_cfg) -> Tuple[str, str]:
    """Always return default persona and current summary (persona persistence removed)."""
    return agent_cfg.default_persona, session.summary or ""
