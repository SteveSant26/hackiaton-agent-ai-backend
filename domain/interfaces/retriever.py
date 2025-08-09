from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional

from langchain_core.documents import Document


class IRetriever(ABC):
    """Contrato para servicios de recuperación semántica.

    Permite desacoplar la orquestación RAG de la implementación concreta
    del vector store o de futuras estrategias híbridas (BM25 + vectores, APIs, etc.).
    """

    @abstractmethod
    def retrieve(
        self, query: str, k: int = 5, filters: Optional[Dict[str, Any]] = None
    ) -> List[Document]:  # pragma: no cover
        raise NotImplementedError

    @abstractmethod
    def build_context(
        self, query: str, k: int = 5, filters: Optional[Dict[str, Any]] = None
    ) -> str:  # pragma: no cover
        raise NotImplementedError

    @abstractmethod
    def retrieve_for_company(
        self, ruc: str, query: str, k: int = 5
    ) -> List[Document]:  # pragma: no cover
        raise NotImplementedError

    @abstractmethod
    def build_company_context(
        self, ruc: str, query: str, k: int = 5
    ) -> str:  # pragma: no cover
        raise NotImplementedError
