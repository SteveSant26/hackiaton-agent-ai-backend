from __future__ import annotations
import datetime
from typing import List
from langchain_core.messages import HumanMessage
from domain.entities.agent.agent_message import AgentMessageEntity

try:
    from langchain_openai import ChatOpenAI  # type: ignore
except Exception:  # pragma: no cover
    ChatOpenAI = None  # type: ignore


async def maybe_update_summary(
    *,
    llm,
    summary_text: str,
    history: List[AgentMessageEntity],
    agent_cfg,
    user_id: str,
    session,
) -> None:
    try:
        if ChatOpenAI is None:
            return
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
            from infrastructure.db.beanie_models.agent_session_document import (
                AgentSessionDocument,
            )

            session_doc = await AgentSessionDocument.find_one(
                {"user_id": user_id, "session_id": session.session_id}
            )
            if session_doc:
                session_doc.summary = new_summary
                session_doc.updated_at = datetime.datetime.now(datetime.timezone.utc)
                await session_doc.save()  # type: ignore
            else:
                session_doc = AgentSessionDocument(
                    user_id=user_id,
                    session_id=session.session_id,
                    summary=new_summary,
                    created_at=datetime.datetime.now(datetime.timezone.utc),
                    updated_at=datetime.datetime.now(datetime.timezone.utc),
                )
                await session_doc.insert()  # type: ignore
            session.summary = new_summary
        except Exception:
            pass
    except Exception:
        return None
