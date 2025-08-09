from __future__ import annotations

"""Dependency providers for RAG retrieval components.

Creates (and caches) a single VectorStoreService instance and exposes a
FastAPI-friendly provider for the IRetriever implementation (RAGRetrievalService).
"""
from functools import lru_cache
from typing import Annotated

from fastapi import Depends

from application.services.rag_retrieval_service import RAGRetrievalService
from domain.interfaces.retriever import IRetriever
from infrastructure.vectorstore.vector_store_service import VectorStoreService


@lru_cache(maxsize=1)
def get_vector_store_service() -> VectorStoreService:
    """Return a singleton VectorStoreService (cached in-process)."""
    return VectorStoreService()


def get_rag_retriever(
    store: Annotated[VectorStoreService, Depends(get_vector_store_service)]
) -> IRetriever:
    """FastAPI dependency that returns an IRetriever backed by the vector store."""
    return RAGRetrievalService(store=store)


__all__ = [
    "get_vector_store_service",
    "get_rag_retriever",
]
