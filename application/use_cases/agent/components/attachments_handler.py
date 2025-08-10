from __future__ import annotations

from typing import Any, Callable, Dict, List, Tuple


async def gather_attachments(
    logger,
    attachments_service,
    vector_aug_service,
    current_session_id: str | None,
    user_id: str,
    file_ids: List[str],
    user_owns_file_fn: Callable[[str, str], Any],
) -> Tuple[List[str], List[Dict[str, Any]]]:
    """Procesa archivos adjuntos y devuelve (text_blocks, image_parts)."""
    logger.debug("[gather_attachments] start file_ids=%s", len(file_ids or []))
    if not file_ids:
        logger.debug("[gather_attachments] no_files")
        return [], []
    safe_ids = [fid for fid in file_ids if await user_owns_file_fn(user_id, fid)]
    logger.debug(
        "[gather_attachments] ownership_filtered kept=%s", len(safe_ids)
    )
    text_pairs, image_parts = await attachments_service.process(safe_ids)
    logger.debug(
        "[gather_attachments] processed text_pairs=%s images=%s",
        len(text_pairs),
        len(image_parts),
    )
    for fid, txt in text_pairs:
        await vector_aug_service.index_text(current_session_id, fid, txt)  # type: ignore[arg-type]
    logger.debug("[gather_attachments] indexed text_blocks=%s", len(text_pairs))
    text_blocks = [t for _fid, t in text_pairs]
    return text_blocks, image_parts


__all__ = ["gather_attachments"]
