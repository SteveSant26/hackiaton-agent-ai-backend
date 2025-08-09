from __future__ import annotations
from typing import List, Dict, Any, Optional
from domain.interfaces.vector_store import IVectorStore
from domain.interfaces.retriever import IRetriever


class RAGRetrievalService(IRetriever):
    """Servicio que envuelve un IVectorStore y construye contextos listos para prompts."""

    def __init__(self, store: IVectorStore):
        self.store = store

    # --- IRetriever --- #
    def retrieve(self, query: str, k: int = 5, filters: Optional[Dict[str, Any]] = None):  # type: ignore[override]
        if not filters:
            return self.store.similarity_search(query, k=k)
        ruc = filters.get("ruc") if filters else None
        if ruc:
            return self.store.similarity_search_by_ruc(ruc, query, k=k)
        return self.store.similarity_search(query, k=k)

    def build_context(
        self, query: str, k: int = 5, filters: Optional[Dict[str, Any]] = None
    ) -> str:
        docs = self.retrieve(query, k=k, filters=filters)
        return self._docs_to_blocks(docs, prefix="R")

    def retrieve_for_company(self, ruc: str, query: str, k: int = 5):  # type: ignore[override]
        return self.store.similarity_search_by_ruc(ruc, query, k=k)

    def build_company_context(self, ruc: str, query: str, k: int = 5) -> str:
        docs = self.retrieve_for_company(ruc, query, k=k)
        return self._docs_to_blocks(docs, prefix="C")

    # --- Helpers --- #
    def _docs_to_blocks(self, docs, prefix: str) -> str:
        blocks = []
        for i, d in enumerate(docs):
            meta = {k: v for k, v in (getattr(d, "metadata", {}) or {}).items() if v}
            blocks.append(
                f"[{prefix}{i}] {getattr(d, 'page_content', '')}\nMETA: {meta}"
            )
        return "\n\n".join(blocks)
