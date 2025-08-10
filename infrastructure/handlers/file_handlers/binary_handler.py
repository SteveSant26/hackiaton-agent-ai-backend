from __future__ import annotations

import base64

from domain.interfaces.file_handler import IFileHandler


class BinaryFallbackHandler(IFileHandler):
    """Último recurso: devuelve base64 de los primeros bytes."""

    def can_handle(self, filename: str, content_type: str) -> bool:
        return True  # siempre, pero se coloca al final del pipeline

    async def handle(self, file_doc, filename: str, content_type: str, data: bytes):
        b64 = base64.b64encode(data[:120000]).decode("utf-8")
        return (
            f"[BIN {filename}] primeros {len(data[:120000])} bytes base64: {b64[:200]}...",
            [],
            None,
        )
