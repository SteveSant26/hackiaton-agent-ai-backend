from __future__ import annotations

from typing import Any, List, Optional


async def maybe_add_vector_context(
    logger,
    *,
    vector_aug_service,
    session_id: str | None,
    agent_cfg,
    parts: List[dict[str, Any]],
    user_content: str,
    override_query: Optional[str] = None,
) -> Optional[str]:
    """Recupera contexto vectorial y lo inserta al inicio de parts.

    Devuelve el texto de contexto añadido o None si no se añadió.
    """
    if not getattr(agent_cfg, "enable_vector_store", False):
        return None
    if not session_id:
        return None
    try:
        query = override_query or user_content
        vr = await vector_aug_service.retrieve(session_id, query)  # type: ignore[arg-type]
    except Exception:  # pragma: no cover
        logger.exception("[vector_context] retrieve_failed")
        return None
    if vr:
        parts.insert(1, {"type": "text", "text": "[Contexto recuperado]\n" + vr})
        logger.debug(
            "[vector_context] added_context_chars=%s",
            len(vr or ""),
        )
        return vr
    return None


__all__ = ["maybe_add_vector_context"]
