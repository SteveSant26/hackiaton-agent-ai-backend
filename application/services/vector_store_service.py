"""Placeholder vector store service.

To implement:
 - Persist embeddings (e.g., FAISS or local sqlite + Chroma)
 - Methods: add_document(session_id, file_id, text_chunks), similarity_search(query, top_k)
 - Use OpenAI embeddings or similar provider; batch to reduce latency.
"""
from __future__ import annotations
from typing import List, Tuple


class VectorStoreService:
    def __init__(self):
        self._ready = False  # flip when backend implemented

    async def add_document(self, session_id: str, file_id: str, chunks: List[str]):  # pragma: no cover - placeholder
        _ = (session_id, file_id, len(chunks))  # reference params to silence linters
        return 0

    async def similarity_search(self, session_id: str, query: str, top_k: int = 4) -> List[Tuple[str, float]]:  # pragma: no cover - placeholder
        _ = (session_id, query, top_k)
        return []

    @property
    def ready(self) -> bool:
        return self._ready
