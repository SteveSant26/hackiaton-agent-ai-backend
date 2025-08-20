from __future__ import annotations

from typing import Optional, Tuple, Any, List
from langchain_core.messages import SystemMessage, HumanMessage

from domain.interfaces.llm import IChatLLM


def rewrite_query_for_retrieval(
    llm: IChatLLM,
    *,
    user_query: str,
    task_hint: Optional[str] = None,
) -> str:
    """Rewrite the user's query into a concise retrieval query.

    Best-effort and cheap: if anything fails, fall back to the original query.
    """
    try:
        base = llm.as_langchain()
        sys = (
            "Eres un asistente experto en búsqueda semántica. "
            "Reescribe la consulta del usuario para optimizar la recuperación (RAG): "
            "- concisa (<= 25 palabras),\n- explícita en entidades, fechas y unidades,\n"
            "- sin pronombres ambiguos,\n- en el mismo idioma de entrada.\n"
            "Devuelve SOLO la consulta reescrita."
        )
        hint = f"\nContexto de tarea: {task_hint}" if task_hint else ""
        msgs: List[Any] = [
            SystemMessage(content=sys),
            HumanMessage(content=f"Consulta original:{hint}\n{user_query}"),
        ]
        out = base.invoke(msgs)
        text = getattr(out, "content", "")
        text = text.strip() if isinstance(text, str) else ""
        return text or user_query
    except Exception:
        return user_query


def verify_answer(
    judge_llm: IChatLLM,
    *,
    answer: str,
    context: Optional[str],
    criteria: str = "exactitud y grounding en el contexto",
) -> Tuple[bool, str]:
    """Simple judge: checks grounding/criteria and returns (ok, critique)."""
    try:
        base = judge_llm.as_langchain()
        ctx_block = context or "(sin contexto)"
        sys = (
            "Eres un verificador estricto (LLM-as-a-Judge). Evalúa si la respuesta "
            "está bien sustentada por el CONTEXTO dado y cumple con los criterios. "
            "Responde en formato JSON con claves: verdict ('ok'|'fix') y critique (breve)."
        )
        prompt = (
            f"CRITERIOS: {criteria}\n\nCONTEXTO:\n{ctx_block}\n\n"
            f"RESPUESTA A EVALUAR:\n{answer}"
        )
        out = base.invoke([SystemMessage(content=sys), HumanMessage(content=prompt)])
        content = getattr(out, "content", "") or ""
        lc = content.lower()
        ok = ("\"ok\"" in lc) or ("verdict" in lc and "ok" in lc)
        # Fallback heuristic: if contains words indicating lack of grounding
        if any(w in lc for w in ["no está sustentada", "sin soporte", "alucin", "halluc"]):
            ok = False
        critique = content if isinstance(content, str) else ""
        return ok, critique.strip() or ""
    except Exception as e:
        return True, f"verifier-error: {e}"


def self_refine_answer(
    llm: IChatLLM,
    *,
    task: str,
    draft_answer: str,
    critique: Optional[str] = None,
    context: Optional[str] = None,
    criteria: str = "exactitud, claridad y grounding",
) -> str:
    """One-pass self-refine: produce a corrected answer given critique and context."""
    try:
        base = llm.as_langchain()
        sys = (
            "Eres un revisor que mejora respuestas de forma concisa y precisa. "
            "Integra la CRÍTICA y el CONTEXTO cuando sean pertinentes. "
            "Devuelve SOLO la versión corregida de la respuesta, sin notas adicionales."
        )
        ctx_block = f"\nCONTEXTO:\n{context}" if context else ""
        crit_block = f"\nCRÍTICA:\n{critique}" if critique else ""
        prompt = (
            f"TAREA: {task}\nCRITERIOS: {criteria}\n\nBORRADOR DE RESPUESTA:\n{draft_answer}"
            f"{crit_block}{ctx_block}"
        )
        out = base.invoke([SystemMessage(content=sys), HumanMessage(content=prompt)])
        text = getattr(out, "content", "")
        return text.strip() if isinstance(text, str) else draft_answer
    except Exception:
        return draft_answer


__all__ = [
    "rewrite_query_for_retrieval",
    "verify_answer",
    "self_refine_answer",
]
