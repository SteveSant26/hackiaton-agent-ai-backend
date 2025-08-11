from __future__ import annotations

from typing import Any, List


async def maybe_add_vector_context(
    logger,
    *,
    vector_aug_service,
    session_id: str | None,
    agent_cfg,
    parts: List[dict[str, Any]],
    user_content: str,
) -> None:
    """Recupera contexto vectorial y lo inserta al inicio de parts.

    Mantiene separada la preocupación de recuperación semántica.
    """
    if not getattr(agent_cfg, "enable_vector_store", False):
        return
    if not session_id:
        return
    try:
        vr = await vector_aug_service.retrieve(session_id, user_content)  # type: ignore[arg-type]
    except Exception:  # pragma: no cover
        logger.exception("[vector_context] retrieve_failed")
        return
    if vr:
        parts.insert(1, {"type": "text", "text": "[Contexto recuperado]\n" + vr})
        logger.debug(
            "[vector_context] added_context_chars=%s",
            len(vr or ""),
        )


__all__ = ["maybe_add_vector_context"]
