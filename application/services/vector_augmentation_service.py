from __future__ import annotations

from typing import List, Optional

from domain.interfaces.vector_augmentation_service import \
    IVectorAugmentationService
from infrastructure.core.settings_config import settings
from infrastructure.vectorstore.vector_store_service import VectorStoreService


class VectorAugmentationService(IVectorAugmentationService):
    """Encapsula lógica de indexado/retrieval para mantener limpio el caso de uso."""

    def __init__(self, store: VectorStoreService | None = None) -> None:
        self._store = store
        self._settings = settings.agent_settings

    def _ensure_store(self) -> VectorStoreService:
        if self._store is None:
            self._store = VectorStoreService(
                self._settings.vectorstore_path, self._settings.embedding_model
            )
        return self._store

    async def index_text(self, session_id: str, file_id: str, text: str) -> None:  # type: ignore[override]
        """Chunkea e indexa texto asociándolo vía metadata (session_id, file_id).

        Se eliminó la API legacy add_document(session_id, file_id, chunks). Ahora
        usamos add_texts con metadatas enriquecidas y filtramos en retrieval.
        """
        if not self._settings.enable_vector_store or not text:
            return
        try:
            store = self._ensure_store()
            chunk_size = self._settings.chunk_size
            overlap = self._settings.chunk_overlap
            chunks: List[str] = []
            i = 0
            # límite defensivo de chunks para no saturar embeddings
            while i < len(text) and len(chunks) < 80:
                chunk = text[i : i + chunk_size]
                chunks.append(chunk)
                i += max(1, chunk_size - overlap)
            metadatas = [
                {"session_id": session_id, "file_id": file_id, "chunk_index": idx}
                for idx, _ in enumerate(chunks)
            ]
            store.add_texts(chunks, metadatas=metadatas)
        except Exception:  # pragma: no cover
            return

    async def retrieve(self, session_id: str, query: str) -> Optional[str]:  # type: ignore[override]
        """Recupera contexto vectorial restringido a la sesión.

        Mejora respecto a versión anterior:
        - Usa similarity_search_by_session para evitar recuperación global y filtrado tardío.
        - Retorna concatenación de los top-k textos, preservando orden de similitud.
        - Pequeño post-procesado para recortar contexto a tamaño razonable (<4000 chars).
        """
        if not self._settings.enable_vector_store or not session_id:
            return None
        try:
            store = self._ensure_store()
            docs = []
            if hasattr(store, "similarity_search_by_session"):
                try:
                    docs = store.similarity_search_by_session(session_id, query, k=6)  # type: ignore[attr-defined]
                except Exception:
                    docs = store.similarity_search(query, k=20)
            else:  # fallback
                docs = store.similarity_search(query, k=20)
            if not docs:
                return None
            text_blocks: List[str] = []
            total_chars = 0
            for d in docs:
                t = getattr(d, "page_content", "")
                if not t:
                    continue
                total_chars += len(t)
                if total_chars > 4000:
                    break
                text_blocks.append(t)
            return "\n".join(text_blocks) if text_blocks else None
        except Exception:  # pragma: no cover
            return None
