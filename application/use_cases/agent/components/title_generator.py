from __future__ import annotations

"""Pequeño helper para generar títulos concisos de sesiones de chat.

Estrategia:
1. Si hay al menos un mensaje de usuario, tomar el primer mensaje de usuario y/o los primeros 2-3 mensajes combinados.
2. Si se dispone de LLM (ChatOpenAI), pedir un resumen ultra corto (<= N chars) del tema.
3. Fallback heurístico: primeras ~7 palabras del primer mensaje de usuario.

Se evita llamar al LLM en cada mensaje: solo cuando aún no hay título y se supera
"title_after_messages".
"""
from typing import List, Optional

from domain.entities.agent.agent_message import AgentMessageEntity

try:
    from langchain_openai import ChatOpenAI  # type: ignore
    from langchain_core.messages import HumanMessage  # type: ignore
except Exception:  # pragma: no cover
    ChatOpenAI = None  # type: ignore
    HumanMessage = None  # type: ignore


def _heuristic_title(history: List[AgentMessageEntity], max_chars: int) -> str:
    first_user = next(
        (m for m in history if m.role == "user" and m.content.strip()), None
    )
    if not first_user:
        return "Nueva sesión"
    text = first_user.content.strip().splitlines()[0]
    # recorte a unas pocas palabras
    words = text.split()
    if len(words) > 8:
        text = " ".join(words[:8]) + "..."
    return text[:max_chars]


def maybe_generate_title(
    *, history: List[AgentMessageEntity], existing_title: Optional[str], agent_cfg
) -> Optional[str]:
    if existing_title:  # ya hay título explícito
        return None
    if len(history) < agent_cfg.title_after_messages:
        return None
    # Intento con LLM si disponible
    if ChatOpenAI is not None and HumanMessage is not None:
        try:
            llm = ChatOpenAI(model=agent_cfg.model_name, temperature=0.0)
            # Tomar primeros mensajes relevantes (máx 6) para contexto de título
            subset = history[:6]
            convo = []
            for m in subset:
                snippet = (m.content or "").replace("\n", " ").strip()
                if len(snippet) > 180:
                    snippet = snippet[:175] + "..."
                convo.append(f"{m.role}: {snippet}")
            prompt = (
                "Genera un título muy corto (máx "
                f"{agent_cfg.title_max_chars} caracteres) en español, descriptivo, sin comillas, "
                "basado en el tema central de la conversación. Evita palabras genéricas como 'Chat' o 'Conversación'. "
                "Formato: solo el título.\n\n" + "\n".join(convo)
            )
            resp = llm.invoke([HumanMessage(content=[{"type": "text", "text": prompt}])])  # type: ignore[arg-type]
            candidate = getattr(resp, "content", "").strip()
            # Limpieza simple
            candidate = candidate.strip('"').strip("'")
            if candidate:
                return candidate[: agent_cfg.title_max_chars]
        except Exception:  # pragma: no cover
            pass
    # Fallback heurístico
    return _heuristic_title(history, agent_cfg.title_max_chars)
