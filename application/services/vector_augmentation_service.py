from __future__ import annotations

from typing import Optional, List

from domain.interfaces.vector_augmentation_service import IVectorAugmentationService
from infrastructure.vectorstore.vector_store_service import VectorStoreService
from infrastructure.core.settings_config import settings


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
        """Recupera contexto vectorial filtrando por session_id en metadata.

        Estrategia: hacemos similarity_search global (k más amplio) y luego
        filtramos los documentos cuya metadata posea el session_id requerido.
        """
        if not self._settings.enable_vector_store or not session_id:
            return None
        try:
            store = self._ensure_store()
            # Buscar más resultados para luego filtrar
            raw_docs = store.similarity_search(query, k=25)
            filtered = [
                d
                for d in raw_docs
                if (getattr(d, "metadata", {}) or {}).get("session_id") == session_id
            ]
            if not filtered:
                return None
            top = filtered[:4]
            blocks: List[str] = []
            for d in top:
                text = getattr(d, "page_content", "")
                blocks.append(text)
            return "\n".join(blocks)
        except Exception:  # pragma: no cover
            return None
