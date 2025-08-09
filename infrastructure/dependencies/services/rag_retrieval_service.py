from __future__ import annotations

"""(Deprecated) RAG retrieval dependency providers removed.

This module is kept as a thin shim so existing imports don't break. All previous
providers (get_vector_store_service, get_rag_retriever) have been removed to
reduce unused code. Any new retrieval should depend directly on VectorAugmentationService
or a future slim retriever adapter.
"""

__all__: list[str] = []
