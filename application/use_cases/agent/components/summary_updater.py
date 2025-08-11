from __future__ import annotations

from typing import List

from langchain_core.messages import HumanMessage

from domain.entities.agent.agent_message import AgentMessageEntity
from domain.repositories.agent_repository import IAgentRepository


async def maybe_update_summary(
    *,
    llm,
    summary_text: str,
    history: List[AgentMessageEntity],
    agent_cfg,
    user_id: str,
    session,
    agent_repository: IAgentRepository,
) -> None:
    try:
        summary_prompt = (
            "Resume de forma concisa (<= "
            f"{agent_cfg.summary_max_chars} chars) los puntos clave y acuerdos de la conversación hasta ahora."
        )
        summary_parts: List[str] = []
        if summary_text:
            summary_parts.append(f"Resumen previo:\n{summary_text}")
        hist_for_summary = history[-120:]
        convo_lines = [f"{m.role}:{m.content}" for m in hist_for_summary]
        summary_parts.append("Conversación:\n" + "\n".join(convo_lines))
        summary_message = HumanMessage(
            content=[
                {
                    "type": "text",
                    "text": f"{summary_prompt}\n\n" + "\n\n".join(summary_parts),
                }
            ]
        )
        summary_resp = llm.invoke([summary_message])
        new_summary = getattr(summary_resp, "content", "")[
            : agent_cfg.summary_max_chars
        ]
        try:
            await agent_repository.update_session(
                user_id=user_id,
                session_id=session.session_id,
                summary_override=new_summary,
            )
            session.summary = new_summary
        except Exception:
            pass
    except Exception:
        return None
